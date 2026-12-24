import logging
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx2
from anyio import from_thread
from authlib.common.errors import AuthlibBaseError
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlmodel import SQLModel

from app.api.deps import SessionDep, check_origin, cookie_scheme
from app.core import auth
from app.core.config import settings
from app.models import AuthSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


class LogoutResponse(SQLModel):
    url: str


@router.get("/login", response_class=RedirectResponse)
async def login(request: Request) -> Any:
    """
    Start sign-in at Synetix ID.
    """
    try:
        return await auth.oauth.synetix.authorize_redirect(
            request, f"{settings.backend_host}{settings.API_V1_STR}/auth/callback"
        )
    except httpx2.HTTPError as exc:
        logger.error("Synetix ID is not available: %s", type(exc).__name__)
        return RedirectResponse(f"{settings.FRONTEND_HOST}/login?error=failed")


@router.get("/callback", response_class=RedirectResponse)
def callback(request: Request, session: SessionDep) -> Any:
    """
    Finish sign-in. Synetix ID sends the browser here.
    """
    try:
        token = from_thread.run(auth.oauth.synetix.authorize_access_token, request)
        claims = auth.Claims.model_validate(token.get("userinfo"))
    except ValidationError as exc:
        # Log the claim names only, not their values.
        logger.warning("sign-in without access: %s", [e["loc"] for e in exc.errors()])
        return RedirectResponse(f"{settings.FRONTEND_HOST}/login?error=no_access")
    except (AuthlibBaseError, httpx2.HTTPError, ValueError) as exc:
        logger.warning("sign-in failed: %s", type(exc).__name__)
        return RedirectResponse(f"{settings.FRONTEND_HOST}/login?error=failed")

    response = RedirectResponse(settings.FRONTEND_HOST)
    response.set_cookie(
        auth.SESSION_COOKIE,
        auth.create_session(session, claims, token),
        max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.cookies_secure,
        samesite="lax",
    )
    return response


@router.post("/logout", dependencies=[Depends(check_origin)])
def logout(
    response: Response,
    session: SessionDep,
    cookie: Annotated[str | None, Depends(cookie_scheme)],
) -> LogoutResponse:
    """
    End the session here, and return the URL that ends it at Synetix ID.
    """
    if cookie:
        auth_session = session.get(AuthSession, auth.hash_token(cookie))
        if auth_session:
            session.delete(auth_session)
            session.commit()
    response.delete_cookie(
        auth.SESSION_COOKIE, httponly=True, secure=settings.cookies_secure
    )
    login_url = f"{settings.FRONTEND_HOST}/login"
    try:
        metadata = from_thread.run(auth.oauth.synetix.load_server_metadata)
        end_session = metadata["end_session_endpoint"]
    except Exception:  # local sign-out must work when Synetix ID is down
        logger.warning("no Synetix ID sign-out URL", exc_info=True)
        return LogoutResponse(url=login_url)
    query = urlencode(
        {
            "client_id": settings.OIDC_CLIENT_ID,
            "post_logout_redirect_uri": login_url,
        }
    )
    return LogoutResponse(url=f"{end_session}?{query}")


@router.get("/manage", response_class=RedirectResponse)
def manage() -> Any:
    """
    Go to Synetix ID, where admins manage people and roles.
    """
    # ponytail: the console has no fixed path yet. Link to it when it ships.
    return RedirectResponse(settings.OIDC_ISSUER)
