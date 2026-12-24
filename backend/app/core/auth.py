"""Sign-in with Synetix ID (OpenID Connect, authorization code + PKCE).

The browser gets only a random session cookie. The refresh token stays in the
database, encrypted. When the access token expires (5 to 15 minutes), the next
request refreshes it and reads the claims again. A role change or a removal in
Synetix ID therefore takes effect here within minutes.
"""

import base64
import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import Any

from authlib.integrations.starlette_client import OAuth, OAuthError
from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col, delete

from app.core.config import settings
from app.models import AuthSession, Organization, User, get_datetime_utc

SESSION_LIFETIME = timedelta(days=7)
MAX_REFRESH_INTERVAL = timedelta(minutes=15)
# The __Host- prefix makes browsers refuse this cookie from a sibling subdomain.
SESSION_COOKIE = "__Host-session" if settings.cookies_secure else "session"

oauth = OAuth()
oauth.register(
    "synetix",
    server_metadata_url=f"{settings.OIDC_ISSUER}/.well-known/openid-configuration",
    client_id=settings.OIDC_CLIENT_ID,
    client_secret=settings.OIDC_CLIENT_SECRET,
    client_kwargs={
        "scope": "openid profile email offline_access",
        "code_challenge_method": "S256",
        "token_endpoint_auth_method": "client_secret_basic",
        "timeout": 10,
    },
)

_fernet = Fernet(
    base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
)


class Claims(BaseModel):
    """The parts of the Synetix ID v1 claims contract that this app uses."""

    sub: str = Field(min_length=1)
    org_id: str = Field(min_length=1)
    org_name: str
    roles: list[str] = Field(min_length=1)  # roles in this product only
    email: str
    name: str | None = None


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def save_identity(session: Session, claims: Claims) -> uuid.UUID:
    """Create or update the organization and the user. Safe under concurrency."""
    org_id = session.execute(
        insert(Organization)
        .values(id=uuid.uuid4(), external_id=claims.org_id, name=claims.org_name)
        .on_conflict_do_update(
            index_elements=["external_id"], set_={"name": claims.org_name}
        )
        .returning(col(Organization.id))
    ).scalar_one()
    values = {
        "organization_id": org_id,
        "email": claims.email,
        "full_name": claims.name,
        "role": "admin" if "admin" in claims.roles else "user",
    }
    user_id: uuid.UUID = session.execute(
        insert(User)
        .values(id=uuid.uuid4(), sub=claims.sub, **values)
        .on_conflict_do_update(index_elements=["sub"], set_=values)
        .returning(col(User.id))
    ).scalar_one()
    return user_id


def store_token(auth_session: AuthSession, token: dict[str, Any]) -> None:
    refresh_token = token.get("refresh_token")
    if refresh_token:
        auth_session.refresh_token = _fernet.encrypt(refresh_token.encode()).decode()
    lifetime = timedelta(seconds=int(token.get("expires_in") or 0))
    auth_session.refresh_at = get_datetime_utc() + min(lifetime, MAX_REFRESH_INTERVAL)


def create_session(session: Session, claims: Claims, token: dict[str, Any]) -> str:
    """Return the value for the session cookie."""
    now = get_datetime_utc()
    session.execute(delete(AuthSession).where(col(AuthSession.expires_at) < now))
    cookie = secrets.token_urlsafe(32)
    auth_session = AuthSession(
        id=hash_token(cookie),
        user_id=save_identity(session, claims),
        refresh_at=now,
        expires_at=now + SESSION_LIFETIME,
    )
    store_token(auth_session, token)
    session.add(auth_session)
    session.commit()
    return cookie


async def refresh_claims(
    encrypted: str | None, sub: str
) -> tuple[Claims, dict[str, Any]] | None:
    """Get new claims from Synetix ID. None means that the session must end.

    A network error is not None: it propagates, so an outage does not sign
    everybody out.
    """
    if not encrypted:
        return None
    try:
        refresh_token = _fernet.decrypt(encrypted.encode()).decode()
    except InvalidToken:  # SECRET_KEY changed
        return None
    try:
        token = await oauth.synetix.fetch_access_token(
            grant_type="refresh_token", refresh_token=refresh_token
        )
    except OAuthError:
        return None
    # Also checks that the new token is for the same user.
    original = {
        "iss": settings.OIDC_ISSUER,
        "sub": sub,
        "aud": settings.OIDC_CLIENT_ID,
    }
    id_token = await oauth.synetix.parse_refreshed_id_token(token, original)
    return (Claims.model_validate(id_token), token) if id_token else None
