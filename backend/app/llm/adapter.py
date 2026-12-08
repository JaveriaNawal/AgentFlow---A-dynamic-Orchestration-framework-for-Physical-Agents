"""One adapter for every model provider.

OpenAI, Google Gemini, Ollama and vLLM all accept the OpenAI chat completions
format. So one function can call any of them, with or without tools.
"""

import json
import time
from dataclasses import asdict, dataclass, field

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
class ToolCall:
    """A tool the model asked to run."""

    id: str
    name: str
    arguments: dict
    raw_arguments: str = ""
    parse_error: str | None = None  # set when the model sent arguments that are not valid JSON

    def to_openai(self) -> dict:
        """The same call in the format the model expects back in the conversation."""
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.name, "arguments": self.raw_arguments or json.dumps(self.arguments)},
        }


@dataclass
class ChatResult:
    provider: str
    model: str
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None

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


def parse_tool_calls(message: dict) -> list[ToolCall]:
    """Read the tool calls from a model reply. Bad JSON arguments are kept, not raised."""
    calls: list[ToolCall] = []
    for index, raw in enumerate(message.get("tool_calls") or []):
        function = raw.get("function") or {}
        raw_args = function.get("arguments")
        if isinstance(raw_args, dict):  # some servers send an object, not a string
            raw_args = json.dumps(raw_args)
        raw_args = raw_args or "{}"
        try:
            arguments = json.loads(raw_args)
            error = None if isinstance(arguments, dict) else "arguments are not a JSON object"
            if error:
                arguments = {}
        except json.JSONDecodeError:
            arguments, error = {}, "arguments are not valid JSON"
        calls.append(
            ToolCall(
                id=raw.get("id") or f"call_{index}",
                name=function.get("name", ""),
                arguments=arguments,
                raw_arguments=raw_args,
                parse_error=error,
            )
        )
    return calls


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
    tools: list[dict] | None = None,
) -> ChatResult:
    """Send one chat request and return the text, tool calls, token counts and latency.

    The model registry builds `cfg` from the database, so any saved model
    can be called the same way. Pass `tools` (OpenAI format) to let the
    model ask for tool calls.
    """
    url = cfg.base_url.rstrip("/") + "/chat/completions"
    payload: dict = {
        "model": cfg.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Authorization": f"Bearer {cfg.api_key}"}

    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.post(url, json=payload, headers=headers)
    latency_ms = int((time.perf_counter() - start) * 1000)
    response.raise_for_status()

    data = response.json()
    usage = data.get("usage") or {}
    choice = data["choices"][0]
    message = choice.get("message") or {}
    return ChatResult(
        provider=cfg.name,
        model=cfg.model,
        text=message.get("content") or "",
        prompt_tokens=usage.get("prompt_tokens", 0) or 0,
        completion_tokens=usage.get("completion_tokens", 0) or 0,
        latency_ms=latency_ms,
        tool_calls=parse_tool_calls(message),
        finish_reason=choice.get("finish_reason"),
    )
