from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt


def create_dev_token(
    secret: str,
    *,
    role: Literal["admin", "user"] = "admin",
    algorithm: str = "HS256",
    hours: int = 8,
) -> str:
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
