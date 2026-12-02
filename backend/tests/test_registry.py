"""Unit tests for the model registry that need no running database."""

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core import security
from app.core.config import get_settings
from app.schemas.registry import ModelCreate, ProviderCreate


def test_mask_hides_the_middle_of_a_key():
    assert security.mask("AIzaSyABCDEFGHx9Q2") == "AIza...x9Q2"
    assert security.mask("short") == "****"
    assert security.mask(None) is None


def test_encrypt_then_decrypt_returns_the_same_key(monkeypatch):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    try:
        token = security.encrypt("my-secret-key")
        assert token != "my-secret-key"
        assert security.decrypt(token) == "my-secret-key"
    finally:
        get_settings.cache_clear()


def test_provider_kind_must_be_cloud_or_local():
    with pytest.raises(ValidationError):
        ProviderCreate(name="ollama", kind="remote", base_url="http://localhost:11434/v1")


def test_model_temperature_must_be_between_0_and_2():
    with pytest.raises(ValidationError):
        ModelCreate(
            provider_id="00000000-0000-0000-0000-000000000000",
            display_name="Test",
            model_name="test",
            default_temperature=3,
        )
