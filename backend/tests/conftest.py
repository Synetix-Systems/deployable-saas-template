import os
import socket
import threading
import time
from collections.abc import Callable, Generator

# The stand-in provider needs a free port, and the app reads the issuer on import.
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
ISSUER = f"http://127.0.0.1:{PORT}"
os.environ.update(
    DEV_OIDC_ISSUER=ISSUER,
    OIDC_ISSUER=ISSUER,
    OIDC_CLIENT_ID="app",
    OIDC_CLIENT_SECRET="app-secret",
    BACKEND_HOST="http://testserver",
    ENVIRONMENT="local",
)

import httpx  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, delete  # noqa: E402

from app.core.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Organization  # noqa: E402
from dev import oidc  # noqa: E402

SignIn = Callable[..., TestClient]


@pytest.fixture(scope="session", autouse=True)
def provider() -> Generator[None, None, None]:
    server = uvicorn.Server(
        uvicorn.Config(oidc.app, host="127.0.0.1", port=PORT, log_level="warning")
    )
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        assert thread.is_alive()
        time.sleep(0.01)
    yield
    server.should_exit = True
    thread.join()


@pytest.fixture
def db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
        session.rollback()
        session.execute(delete(Organization))  # cascades to every other table
        session.commit()


def finish_sign_in(
    client: TestClient,
    email: str = "ada@example.com",
    org: str = "Acme",
    role: str = "admin",
) -> httpx.Response:
    """Do what the browser does. Return the response of the callback."""
    r = client.get("/api/v1/auth/login", follow_redirects=False)
    r = httpx.post(
        r.headers["location"],
        data={"name": "Test Person", "email": email, "org": org, "role": role},
    )
    return client.get(r.headers["location"], follow_redirects=False)


@pytest.fixture
def sign_in(db: Session) -> Generator[SignIn, None, None]:  # noqa: ARG001
    clients = []

    def _sign_in(**person: str) -> TestClient:
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        r = finish_sign_in(client, **person)
        assert r.headers["location"] == "http://localhost:5173", r.headers["location"]
        return client

    yield _sign_in
    for client in clients:
        client.__exit__(None, None, None)
