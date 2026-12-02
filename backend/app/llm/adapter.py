"""One adapter for every model provider.

OpenAI, Google Gemini, Ollama and vLLM all accept the OpenAI chat completions
format. So one function can call any of them. Later stages add tool calling,
retries and fallback on top of this file.
"""

import time
from dataclasses import asdict, dataclass

import httpx

from app.core.config import Settings, get_settings

PROVIDERS = ("openai", "gemini", "ollama", "vllm")


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    model: str
    api_key: str = ""


@dataclass
class ChatResult:
    provider: str
    model: str
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int

    def to_dict(self) -> dict:
        return asdict(self)


class ProviderNotConfigured(Exception):
    """Raised when a provider has no model name or no API key."""


def provider_config(name: str, settings: Settings | None = None) -> ProviderConfig:
    s = settings or get_settings()
    table = {
        "openai": ProviderConfig("openai", s.openai_base_url, s.openai_model, s.openai_api_key),
        "gemini": ProviderConfig("gemini", s.gemini_base_url, s.gemini_model, s.gemini_api_key),
        # Local servers do not check the key, but the header must not be empty.
        "ollama": ProviderConfig("ollama", s.ollama_base_url, s.ollama_model, "ollama"),
        "vllm": ProviderConfig("vllm", s.vllm_base_url, s.vllm_model, "vllm"),
    }
    if name not in table:
        raise ValueError(f"Unknown provider '{name}'. Use one of {PROVIDERS}.")
    cfg = table[name]
    if not cfg.model:
        raise ProviderNotConfigured(f"Set the model name for '{name}' in backend/.env")
    if name in ("openai", "gemini") and not cfg.api_key:
        raise ProviderNotConfigured(f"Set the API key for '{name}' in backend/.env")
    return cfg


async def chat(
    provider: str,
    messages: list[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int = 256,
    timeout_s: float = 60.0,
) -> ChatResult:
    """Call a provider using the settings in backend/.env (used by the model test script)."""
    return await chat_with(
        provider_config(provider),
        messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_s=timeout_s,
    )


async def chat_with(
    cfg: ProviderConfig,
    messages: list[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int = 256,
    timeout_s: float = 60.0,
) -> ChatResult:
    """Send one chat request and return the text, token counts and latency.

    The model registry builds `cfg` from the database, so any saved model
    can be called the same way.
    """
    provider = cfg.name
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": cfg.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Authorization": f"Bearer {cfg.api_key}"}

    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.post(url, json=payload, headers=headers)
    latency_ms = int((time.perf_counter() - start) * 1000)
    response.raise_for_status()

    data = response.json()
    usage = data.get("usage") or {}
    return ChatResult(
        provider=provider,
        model=cfg.model,
        text=data["choices"][0]["message"].get("content") or "",
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
        latency_ms=latency_ms,
    )
