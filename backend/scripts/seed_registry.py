"""Fill the registry with our providers and models from backend/.env.

Run from the backend folder (safe to run again, it skips what already exists):
    python -m scripts.seed_registry

API keys are NOT copied into the database here. The registry falls back to
the keys in backend/.env until a key is saved through the API or the UI.
"""

import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import LLMModel, Provider
from app.db.session import SessionLocal


async def main() -> None:
    s = get_settings()
    providers = [
        ("openai", "cloud", s.openai_base_url, s.openai_model, "OpenAI model"),
        ("gemini", "cloud", s.gemini_base_url, s.gemini_model, "Gemini model"),
        ("ollama", "local", s.ollama_base_url, s.ollama_model, "Ollama model"),
        ("vllm", "local", s.vllm_base_url, s.vllm_model, "vLLM model"),
    ]

    async with SessionLocal() as session:
        for name, kind, base_url, model_name, label in providers:
            provider = await session.scalar(select(Provider).where(Provider.name == name))
            if provider is None:
                provider = Provider(name=name, kind=kind, base_url=base_url.rstrip("/"))
                session.add(provider)
                await session.flush()
                print(f"Added provider {name}")
            else:
                print(f"Provider {name} already exists")

            if not model_name:
                print(f"  No model name in .env for {name}, skipped")
                continue
            exists = await session.scalar(
                select(LLMModel).where(
                    LLMModel.provider_id == provider.id, LLMModel.model_name == model_name
                )
            )
            if exists:
                print(f"  Model {model_name} already exists")
                continue
            session.add(
                LLMModel(
                    provider_id=provider.id,
                    display_name=f"{label}: {model_name}",
                    model_name=model_name,
                    cost_input_per_1m=0 if kind == "local" else None,
                    cost_output_per_1m=0 if kind == "local" else None,
                )
            )
            print(f"  Added model {model_name}")
        await session.commit()
    print("Done. Open http://localhost:8000/docs and try GET /registry/models")


if __name__ == "__main__":
    asyncio.run(main())
