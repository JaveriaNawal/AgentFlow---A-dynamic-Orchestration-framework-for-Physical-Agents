"""Tests for passwords, login tokens and the login switch (no database needed)."""

import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import auth
from app.core.config import get_settings
from app.schemas.auth import LoginRequest, UserCreate


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-that-is-long-enough-for-hs256-signing")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_password_hash_is_not_the_password():
    stored = auth.hash_password("agentflow123")
    assert "agentflow123" not in stored and stored.startswith("scrypt$")


def test_right_and_wrong_passwords():
    stored = auth.hash_password("agentflow123")
    assert auth.verify_password("agentflow123", stored)
    assert not auth.verify_password("wrong-password", stored)
    assert not auth.verify_password("agentflow123", "not-a-real-hash")


def test_same_password_gives_different_hashes():
    assert auth.hash_password("same") != auth.hash_password("same")


def test_token_round_trip(secret):
    user_id = uuid.uuid4()
    token, expires_in = auth.create_access_token(user_id, "admin")
    data = auth.decode_access_token(token)
    assert data["sub"] == str(user_id) and data["role"] == "admin"
    assert expires_in == 720 * 60


def test_changed_token_is_rejected(secret):
    token, _ = auth.create_access_token(uuid.uuid4(), "developer")
    with pytest.raises(jwt.InvalidTokenError):
        auth.decode_access_token(token[:-2] + ("AA" if token[-2:] != "AA" else "BB"))


def test_expired_token_is_rejected(secret, monkeypatch):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "-1")
    get_settings.cache_clear()
    token, _ = auth.create_access_token(uuid.uuid4(), "developer")
    with pytest.raises(jwt.ExpiredSignatureError):
        auth.decode_access_token(token)


def test_missing_secret_gives_a_clear_error(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(auth.AuthNotConfigured):
            auth.create_access_token(uuid.uuid4(), "admin")
    finally:
        get_settings.cache_clear()


def test_email_is_checked_and_lower_cased():
    assert LoginRequest(email=" Javeria@Namal.EDU.pk ", password="x").email == "javeria@namal.edu.pk"
    with pytest.raises(ValidationError):
        LoginRequest(email="not-an-email", password="x")


def test_new_user_needs_a_long_password():
    with pytest.raises(ValidationError):
        UserCreate(email="a@b.co", full_name="Test User", password="short")


def test_protected_route_needs_token_only_when_switched_on(monkeypatch):
    from app.main import app

    client = TestClient(app)
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    assert client.get("/models/providers").status_code == 200

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()
    try:
        assert client.get("/models/providers").status_code == 401
        assert client.get("/health").status_code != 401  # health stays open
    finally:
        get_settings.cache_clear()
