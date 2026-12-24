from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core import auth
from app.core.config import Settings, settings
from app.main import app
from app.models import AuthSession, User, get_datetime_utc
from dev import oidc
from tests.conftest import SignIn, finish_sign_in

ME = "/api/v1/users/me"


def expire_token(db: Session) -> None:
    for s in db.exec(select(AuthSession)).all():
        s.refresh_at = get_datetime_utc() - timedelta(seconds=1)
        db.add(s)
    db.commit()


def test_not_signed_in() -> None:
    client = TestClient(app)
    assert client.get(ME).status_code == 401
    client.cookies.set("session", "guess")
    assert client.get(ME).status_code == 401


def test_cookie_and_stored_secrets(sign_in: SignIn, db: Session) -> None:
    client = sign_in()
    r = finish_sign_in(client)
    cookie = next(
        c for c in r.headers.get_list("set-cookie") if c.startswith("session=")
    )
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    value = cookie.split("=", 1)[1].split(";")[0]
    row = db.get(AuthSession, auth.hash_token(value))
    assert row and row.refresh_token
    assert value != row.id
    assert row.refresh_token not in oidc.refresh_tokens  # encrypted


def test_no_role_means_no_access(db: Session) -> None:
    with TestClient(app) as client:
        r = finish_sign_in(client, role="")
        assert r.headers["location"].endswith("/login?error=no_access")
        assert client.get(ME).status_code == 401
    assert db.exec(select(User)).all() == []


def test_callback_without_login_fails(sign_in: SignIn) -> None:
    """A forged callback (login CSRF) has no matching state."""
    sign_in()
    with TestClient(app) as victim:
        r = victim.get("/api/v1/auth/callback?code=x&state=y", follow_redirects=False)
        assert r.headers["location"].endswith("/login?error=failed")
        assert victim.get(ME).status_code == 401


def test_role_change_applies_on_refresh(sign_in: SignIn, db: Session) -> None:
    client = sign_in()
    oidc.users[oidc.number("ada@example.com")]["roles"] = ["user"]
    assert client.get(ME).json()["role"] == "admin"  # token still valid
    expire_token(db)
    assert client.get(ME).json()["role"] == "user"


@pytest.mark.parametrize("change", ["removed", "no roles"])
def test_lost_access_ends_the_session(
    sign_in: SignIn, db: Session, change: str
) -> None:
    client = sign_in()
    sub = oidc.number("ada@example.com")
    if change == "removed":
        del oidc.users[sub]
    else:
        oidc.users[sub]["roles"] = []
    expire_token(db)
    assert client.get(ME).status_code == 401
    db.expire_all()
    assert db.exec(select(AuthSession)).all() == []


def test_parallel_requests_refresh_once(sign_in: SignIn, db: Session) -> None:
    """A refresh token works once, so a second use would end the session."""
    client = sign_in()
    expire_token(db)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: client.get(ME).status_code, range(8)))
    assert codes == [200] * 8


def test_outage_does_not_sign_out(
    sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = sign_in()
    expire_token(db)

    async def down(*_: object, **__: object) -> None:
        raise httpx2.ConnectError("down")

    with monkeypatch.context() as m:
        m.setattr(auth.oauth.synetix, "fetch_access_token", down)
        assert client.get(ME).status_code == 503
    assert client.get(ME).status_code == 200


@pytest.mark.parametrize("claim", ["sub", "aud", "iss"])
def test_refresh_refuses_a_token_for_somebody_else(
    sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch, claim: str
) -> None:
    client = sign_in()
    encode = oidc.jwt.encode
    monkeypatch.setattr(
        oidc.jwt, "encode", lambda h, c, k: encode(h, {**c, claim: "other"}, k)
    )
    expire_token(db)
    assert client.get(ME).status_code == 401


def test_refresh_refuses_a_wrong_signature(
    sign_in: SignIn, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = sign_in()
    other = oidc.RSAKey.generate_key(2048, {"kid": "dev"})
    encode = oidc.jwt.encode
    monkeypatch.setattr(oidc.jwt, "encode", lambda h, c, _: encode(h, c, other))
    expire_token(db)
    assert client.get(ME).status_code == 401


def test_session_expires(sign_in: SignIn, db: Session) -> None:
    client = sign_in()
    row = db.exec(select(AuthSession)).one()
    row.expires_at = get_datetime_utc()
    db.add(row)
    db.commit()
    assert client.get(ME).status_code == 401


def test_logout(sign_in: SignIn, db: Session) -> None:
    client = sign_in()
    cookie = client.cookies["session"]
    url = client.post("/api/v1/auth/logout").json()["url"]
    assert url.startswith(f"{settings.OIDC_ISSUER}/logout?client_id=app&")
    assert db.exec(select(AuthSession)).all() == []
    client.cookies.set("session", cookie)
    assert client.get(ME).status_code == 401


def test_other_origins_cannot_write(sign_in: SignIn) -> None:
    client = sign_in()
    evil = {"origin": "https://other.synetix-systems.com"}
    r = client.post("/api/v1/items/", json={"title": "x"}, headers=evil)
    assert r.status_code == 403
    assert client.post("/api/v1/auth/logout", headers=evil).status_code == 403
    good = {"origin": settings.FRONTEND_HOST}
    r = client.post("/api/v1/items/", json={"title": "x"}, headers=good)
    assert r.status_code == 200


@pytest.mark.parametrize(
    "bad",
    [
        {"OIDC_ISSUER": "http://id.example.com"},
        {"OIDC_ISSUER": ""},
        {"OIDC_CLIENT_SECRET": ""},
        {"FRONTEND_HOST": "http://app.example.com"},
    ],
)
def test_deployed_environment_refuses_unsafe_settings(bad: dict[str, str]) -> None:
    good = {
        "ENVIRONMENT": "production",
        "SECRET_KEY": "x" * 32,
        "POSTGRES_PASSWORD": "x" * 32,
        "FRONTEND_HOST": "https://app.example.com",
        "BACKEND_HOST": "",
        "OIDC_ISSUER": "https://id.example.com",
        "OIDC_CLIENT_ID": "a",
        "OIDC_CLIENT_SECRET": "b",
    }
    deployed = Settings(**good)  # type: ignore[arg-type]
    assert deployed.backend_host == "https://app.example.com"
    assert deployed.cookies_secure
    with pytest.raises(ValueError):
        Settings(**{**good, **bad})  # type: ignore[arg-type]
