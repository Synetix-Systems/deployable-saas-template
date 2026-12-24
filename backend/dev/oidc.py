"""Stand-in for Synetix ID. DEVELOPMENT AND TESTS ONLY.

It signs in anybody as anybody, with the claims of the Synetix ID v1 contract.
The production image does not contain this file, and the app refuses an http://
issuer outside ENVIRONMENT=local.

Run it with: uv run fastapi dev dev/oidc.py --port 8090
"""

import base64
import hashlib
import html
import os
import secrets
import time
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from joserfc import jwt
from joserfc.jwk import RSAKey

ISSUER = os.environ.get("DEV_OIDC_ISSUER", "http://localhost:8090")
TOKEN_LIFETIME = 300

app = FastAPI()
key = RSAKey.generate_key(2048, {"kid": "dev", "use": "sig", "alg": "RS256"})
users: dict[str, dict[str, Any]] = {}  # sub -> claims. Tests change these.
codes: dict[str, dict[str, str]] = {}
refresh_tokens: dict[str, str] = {}  # token -> sub

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>Stand-in Synetix ID</title>
<style>body{{font:16px/1.5 system-ui;max-width:22rem;margin:4rem auto;padding:0 1rem}}
label{{display:block;margin:.75rem 0}}input,select,button{{font:inherit;width:100%;
box-sizing:border-box;padding:.5rem}}</style>
<h1>Stand-in Synetix ID</h1><p>Development only. Sign in as anybody.</p>
<form method="post" action="/authorize?{query}">
<label>Name <input name="name" value="Ada Admin" required></label>
<label>Email <input name="email" type="email" value="ada@example.com" required></label>
<label>Organization <input name="org" value="Acme" required></label>
<label>Role <select name="role"><option>admin<option>user
<option value="">no access</select></label>
<button>Sign in</button></form></html>"""


def number(text: str) -> str:
    """Synetix ID uses numeric strings as IDs."""
    return str(int(hashlib.sha256(text.encode()).hexdigest()[:15], 16))


@app.get("/.well-known/openid-configuration")
def discovery() -> dict[str, Any]:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks",
        "end_session_endpoint": f"{ISSUER}/logout",
        "id_token_signing_alg_values_supported": ["RS256"],
    }


@app.get("/jwks")
def jwks() -> dict[str, Any]:
    return {"keys": [key.as_dict(private=False)]}


@app.get("/authorize", response_class=HTMLResponse)
def authorize_page(request: Request) -> str:
    return PAGE.format(query=html.escape(request.url.query))


@app.post("/authorize")
def authorize(
    redirect_uri: str,
    state: str,
    nonce: str,
    code_challenge: str,
    client_id: str,
    name: Annotated[str, Form()],
    email: Annotated[str, Form()],
    org: Annotated[str, Form()],
    role: Annotated[str, Form()] = "",
) -> RedirectResponse:
    sub = number(email)
    users[sub] = {
        "sub": sub,
        "name": name,
        "email": email,
        "org_id": number(org),
        "org_slug": org.lower().replace(" ", "-"),
        "org_name": org,
        "org_role": "admin" if role == "admin" else "member",
        "roles": [role] if role else [],
    }
    code = secrets.token_urlsafe()
    codes[code] = {
        "sub": sub,
        "nonce": nonce,
        "challenge": code_challenge,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
    }
    query = urlencode({"code": code, "state": state})
    return RedirectResponse(f"{redirect_uri}?{query}", status_code=303)


@app.post("/token")
def token(
    request: Request,
    grant_type: Annotated[str, Form()],
    code: Annotated[str, Form()] = "",
    code_verifier: Annotated[str, Form()] = "",
    redirect_uri: Annotated[str, Form()] = "",
    refresh_token: Annotated[str, Form()] = "",
) -> Any:
    basic = request.headers.get("authorization", "").removeprefix("Basic ")
    client_id = base64.b64decode(basic).decode().partition(":")[0]
    extra: dict[str, Any] = {}
    if grant_type == "authorization_code":
        grant = codes.pop(code, None)
        digest = hashlib.sha256(code_verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if (
            not grant
            or grant["challenge"] != challenge
            or grant["redirect_uri"] != redirect_uri
            or grant["client_id"] != client_id
        ):
            return error()
        sub, extra["nonce"] = grant["sub"], grant["nonce"]
    elif grant_type == "refresh_token":
        sub = refresh_tokens.pop(refresh_token, "")  # each one works once
    else:
        raise HTTPException(400)
    if sub not in users:
        return error()
    now = int(time.time())
    claims = {
        **users[sub],
        **extra,
        "iss": ISSUER,
        "aud": client_id,
        "iat": now,
        "exp": now + TOKEN_LIFETIME,
    }
    new_refresh_token = secrets.token_urlsafe()
    refresh_tokens[new_refresh_token] = sub
    return {
        "access_token": secrets.token_urlsafe(),
        "token_type": "Bearer",
        "expires_in": TOKEN_LIFETIME,
        "refresh_token": new_refresh_token,
        "id_token": jwt.encode({"alg": "RS256", "kid": "dev"}, claims, key),
    }


def error() -> Any:
    from fastapi.responses import JSONResponse

    return JSONResponse({"error": "invalid_grant"}, status_code=400)


@app.get("/logout")
def logout(post_logout_redirect_uri: str) -> RedirectResponse:
    return RedirectResponse(post_logout_redirect_uri)


@app.get("/", response_class=HTMLResponse)
def console() -> str:
    return "<title>Stand-in console</title><p>Synetix ID manages people here.</p>"
