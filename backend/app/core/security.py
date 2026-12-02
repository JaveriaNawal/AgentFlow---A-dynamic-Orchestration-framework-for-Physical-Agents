"""Encryption for secrets saved in the database, such as provider API keys.

Keys are encrypted with Fernet. The encryption key lives only in backend/.env
(ENCRYPTION_KEY), so a copy of the database alone does not reveal any API key.
"""

from cryptography.fernet import Fernet

from app.core.config import get_settings


class EncryptionNotConfigured(Exception):
    """Raised when ENCRYPTION_KEY is missing from backend/.env."""


def _fernet() -> Fernet:
    key = get_settings().encryption_key
    if not key:
        raise EncryptionNotConfigured(
            "Set ENCRYPTION_KEY in backend/.env before saving API keys"
        )
    return Fernet(key.encode())


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def mask(secret: str | None) -> str | None:
    """Show only the start and end of a secret, for example 'AIza...x9Q2'."""
    if not secret:
        return None
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}...{secret[-4:]}"
