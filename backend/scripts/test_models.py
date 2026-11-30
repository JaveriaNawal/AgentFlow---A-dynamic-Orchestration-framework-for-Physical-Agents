"""Stage 1 check: send one test prompt to every configured model.

Run from the backend folder:
    python -m scripts.test_models            (all providers)
    python -m scripts.test_models ollama     (one provider)

Stage 1 is done when at least one local and one cloud model answer.
"""

import asyncio
import sys

import httpx

from app.llm.adapter import PROVIDERS, ProviderNotConfigured, chat

PROMPT = [{"role": "user", "content": "Reply in one short sentence: what is an AI agent?"}]


async def try_provider(name: str) -> bool:
    try:
        r = await chat(name, PROMPT, max_tokens=60)
    except ProviderNotConfigured as exc:
        print(f"[SKIP] {name:7} {exc}")
        return False
    except httpx.HTTPStatusError as exc:
        print(f"[FAIL] {name:7} HTTP {exc.response.status_code}: {exc.response.text[:200]}")
        return False
    except httpx.RequestError as exc:
        print(f"[FAIL] {name:7} cannot reach server ({exc.__class__.__name__}). Is it running?")
        return False
    print(
        f"[ OK ] {name:7} {r.model} | {r.latency_ms} ms | "
        f"{r.prompt_tokens}+{r.completion_tokens} tokens\n         {r.text.strip()}"
    )
    return True


async def main() -> None:
    names = sys.argv[1:] or list(PROVIDERS)
    results = {n: await try_provider(n) for n in names}
    local_ok = results.get("ollama") or results.get("vllm")
    cloud_ok = results.get("openai") or results.get("gemini")
    print()
    if local_ok and cloud_ok:
        print("Stage 1 model check passed: one local and one cloud model answered.")
    else:
        print("Not yet: Stage 1 needs at least one local and one cloud model to answer.")


if __name__ == "__main__":
    asyncio.run(main())
