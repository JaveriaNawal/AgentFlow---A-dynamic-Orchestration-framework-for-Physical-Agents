"""Unit tests that need no database, no Redis and no model server."""

import pytest

from app.core.config import Settings
from app.llm.adapter import ProviderNotConfigured, provider_config


def test_local_provider_needs_no_key():
    s = Settings(ollama_model="llama3.1:8b")
    cfg = provider_config("ollama", s)
    assert cfg.base_url.endswith("/v1")
    assert cfg.api_key  # a dummy key is always sent


def test_cloud_provider_without_key_is_rejected():
    s = Settings(openai_api_key="", openai_model="any-model")
    with pytest.raises(ProviderNotConfigured):
        provider_config("openai", s)


def test_provider_without_model_is_rejected():
    s = Settings(gemini_api_key="key", gemini_model="")
    with pytest.raises(ProviderNotConfigured):
        provider_config("gemini", s)


def test_unknown_provider_is_rejected():
    with pytest.raises(ValueError):
        provider_config("not-a-provider", Settings())
