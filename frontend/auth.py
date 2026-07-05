from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt


class AuthError(Exception):
    """Raised when login or token exchange fails."""


def create_dev_token(
    secret: str,
    *,
    role: Literal["admin", "user"] = "admin",
    algorithm: str = "HS256",
    hours: int = 8,
) -> str:
    """Option 1 — local dev: sign a JWT with the same secret as the backend."""
    exp = datetime.now(timezone.utc) + timedelta(hours=hours)
    email = "admin@capstone.local" if role == "admin" else "user@capstone.local"

    if role == "admin":
        permissions = ["*:*.*"]
        permissions_map = None
    else:
        permissions = ["*:read.*"]
        permissions_map = {"*": ["read.*"]}

    payload = {
        "sub": email,
        "email": email,
        "roles": [role],
        "exp": int(exp.timestamp()),
        "permissions": permissions,
    }
    if permissions_map:
        payload["permissions_map"] = permissions_map

    return jwt.encode(payload, secret, algorithm=algorithm)


def keycloak_token_url(issuer: str) -> str:
    return f"{issuer.rstrip('/')}/protocol/openid-connect/token"


def login_with_keycloak(
    username: str,
    password: str,
    *,
    token_url: str,
    client_id: str,
    client_secret: str | None = None,
) -> dict[str, Any]:
    """
    Option 2 — production: exchange username/password for tokens at the IdP.

    Requires Keycloak client setting: Direct access grants enabled
    (or use authorization-code redirect flow in a SPA — see docs).
    """
    if not username.strip() or not password:
        raise AuthError("Username and password are required.")

    try:
        import httpx
    except ImportError as exc:
        raise AuthError(
            "httpx is not installed. Run: pip install -r requirements.txt"
        ) from exc

    data = {
        "grant_type": "password",
        "client_id": client_id,
        "username": username.strip(),
        "password": password,
    }
    if client_secret:
        data["client_secret"] = client_secret

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except httpx.RequestError as exc:
        raise AuthError(f"Could not reach identity server: {exc}") from exc

    if response.status_code >= 400:
        detail = response.text
        try:
            body = response.json()
            detail = body.get("error_description") or body.get("error") or detail
        except Exception:
            pass
        raise AuthError(str(detail))

    body = response.json()
    access_token = body.get("access_token")
    if not access_token:
        raise AuthError("Identity server did not return an access_token.")

    return {
        "access_token": access_token,
        "refresh_token": body.get("refresh_token"),
        "expires_in": body.get("expires_in"),
        "token_type": body.get("token_type", "Bearer"),
    }


def decode_token_claims(token: str) -> dict[str, Any]:
    """Read claims for display only — does not verify signature."""
    return jwt.decode(token, options={"verify_signature": False})


def token_user_label(token: str) -> str:
    try:
        claims = decode_token_claims(token)
    except Exception:
        return "Signed in"
    return str(
        claims.get("email")
        or claims.get("preferred_username")
        or claims.get("sub")
        or "Signed in"
    )
