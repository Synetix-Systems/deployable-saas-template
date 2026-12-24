from collections.abc import Generator
from typing import Annotated

import httpx2
from anyio import from_thread
from authlib.common.errors import AuthlibBaseError
from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyCookie
from sqlmodel import Session

from app.core import auth
from app.core.config import settings
from app.core.db import engine
from app.models import AuthSession, User, get_datetime_utc

cookie_scheme = APIKeyCookie(name=auth.SESSION_COOKIE, auto_error=False)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]


def check_origin(request: Request) -> None:
    """Stop cross-site requests that carry the session cookie.

    SameSite=Lax is not sufficient: products on sibling subdomains are same-site.
    """
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and origin not in (*settings.all_cors_origins, settings.backend_host)
    ):
        raise HTTPException(status_code=403, detail="Origin not allowed")


# Sync on purpose: it runs in a worker thread, so the row lock cannot block the
# event loop while another request waits for Synetix ID.
def get_current_user(
    session: SessionDep,
    cookie: Annotated[str | None, Depends(cookie_scheme)],
    _: Annotated[None, Depends(check_origin)],
) -> User:
    unauthorized = HTTPException(status_code=401, detail="Not signed in")
    if not cookie:
        raise unauthorized
    session_id = auth.hash_token(cookie)
    auth_session = session.get(AuthSession, session_id)
    now = get_datetime_utc()
    if not auth_session or auth_session.expires_at <= now:
        raise unauthorized

    if auth_session.refresh_at <= now:
        # Refresh tokens work once. The lock makes parallel requests wait, and
        # then use the result of the first one.
        auth_session = session.get(
            AuthSession, session_id, with_for_update=True, populate_existing=True
        )
        if not auth_session:
            raise unauthorized
        if auth_session.refresh_at <= now:
            try:
                result = from_thread.run(
                    auth.refresh_claims,
                    auth_session.refresh_token,
                    auth_session.user.sub,
                )
            except httpx2.HTTPError:
                raise HTTPException(
                    status_code=503, detail="Synetix ID is not available"
                )
            except (
                AuthlibBaseError,
                ValueError,
            ):  # bad signature, or claims outside the contract
                result = None
            if result is None:
                session.delete(auth_session)
                session.commit()
                raise unauthorized
            claims, token = result
            auth_session.user_id = auth.save_identity(session, claims)
            auth.store_token(auth_session, token)
            session.add(auth_session)
        session.commit()

    user = session.get(User, auth_session.user_id)
    if not user:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_admin(current_user: CurrentUser) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return current_user


CurrentAdmin = Annotated[User, Depends(get_current_admin)]
