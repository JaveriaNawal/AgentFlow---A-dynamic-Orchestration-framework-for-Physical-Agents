"""Retries with backoff and a fallback chain for model calls.

A cloud model can fail for a short time: 429 (too many requests), 5xx errors
or a timeout. Then we wait and try again. If it still fails, the next model in
the chain is used, for example a local Ollama model after Gemini.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

import httpx

RETRY_STATUS = {408, 429, 500, 502, 503, 504}
DEFAULT_DELAYS = (2.0, 5.0)  # seconds to wait before the 2nd and 3rd try


def is_retryable(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response is not None and exc.response.status_code in RETRY_STATUS
    return isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError))


async def with_retries(
    call: Callable[[], Awaitable],
    delays: Sequence[float] = DEFAULT_DELAYS,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
):
    """Run `call`. On a short failure wait and try again, once per delay."""
    for delay in delays:
        try:
            return await call()
        except Exception as exc:
            if not is_retryable(exc):
                raise
            await sleep(delay)
    return await call()


async def with_fallbacks(
    calls: Sequence[Callable[[], Awaitable]],
    delays: Sequence[float] = DEFAULT_DELAYS,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
):
    """Try each call in order (each with retries). Raise the last error if all fail."""
    last: Exception | None = None
    for call in calls:
        try:
            return await with_retries(call, delays, sleep)
        except Exception as exc:  # go on with the next model
            last = exc
    raise last or RuntimeError("No model to call")
