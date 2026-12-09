"""Retries and fallbacks for model calls. No network is used."""

import asyncio

import httpx
import pytest

from app.llm.resilience import is_retryable, with_fallbacks, with_retries


def http_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://test")
    return httpx.HTTPStatusError("err", request=request, response=httpx.Response(status, request=request))


async def no_sleep(_):
    return None


def flaky(errors, result="ok"):
    state = {"calls": 0}

    async def call():
        state["calls"] += 1
        if errors:
            raise errors.pop(0)
        return result

    return call, state


def test_429_and_timeouts_are_retried_but_400_is_not():
    assert is_retryable(http_error(429)) and is_retryable(http_error(503))
    assert is_retryable(httpx.ReadTimeout("slow"))
    assert not is_retryable(http_error(400)) and not is_retryable(ValueError("bad"))


def test_retry_after_two_429s():
    call, state = flaky([http_error(429), http_error(429)])
    assert asyncio.run(with_retries(call, sleep=no_sleep)) == "ok"
    assert state["calls"] == 3


def test_bad_request_fails_at_once():
    call, state = flaky([http_error(400)])
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(with_retries(call, sleep=no_sleep))
    assert state["calls"] == 1


def test_local_model_is_used_when_cloud_keeps_failing():
    cloud, cloud_state = flaky([http_error(429)] * 3, "cloud")
    local, _ = flaky([], "local")
    assert asyncio.run(with_fallbacks([cloud, local], sleep=no_sleep)) == "local"
    assert cloud_state["calls"] == 3


def test_last_error_is_raised_when_all_fail():
    a, _ = flaky([http_error(400)])
    b, _ = flaky([http_error(401)])
    with pytest.raises(httpx.HTTPStatusError) as info:
        asyncio.run(with_fallbacks([a, b], sleep=no_sleep))
    assert info.value.response.status_code == 401
