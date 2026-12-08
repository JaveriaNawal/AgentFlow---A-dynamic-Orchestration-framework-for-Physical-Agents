"""Passwords and login tokens.

Passwords are hashed with scrypt (built into Python, no extra package).
Login tokens are JWTs signed with JWT_SECRET from backend/.env.
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

# scrypt settings: strong enough for login, about 0.1 s per check.
_N, _R, _P = 2**14, 8, 1


class AuthNotConfigured(Exception):
    """Raised when JWT_SECRET is missing from backend/.env."""


# ---------- Passwords ----------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt${}${}${}${}${}".format(
        _N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(digest).decode()
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)  # same time for right and wrong passwords


# ---------- Tokens ----------

def _secret() -> str:
    secret = get_settings().jwt_secret
    if not secret:
        raise AuthNotConfigured("Set JWT_SECRET in backend/.env before using login")
    return secret


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, int]:
    """Return the token and how many seconds it stays valid."""
    minutes = get_settings().jwt_expire_minutes
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "role": role, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, _secret(), algorithm="HS256"), minutes * 60


def decode_access_token(token: str) -> dict:
    """Return the token data, or raise jwt.InvalidTokenError (expired, changed or fake)."""
    return jwt.decode(token, _secret(), algorithms=["HS256"], options={"require": ["sub", "exp"]})
