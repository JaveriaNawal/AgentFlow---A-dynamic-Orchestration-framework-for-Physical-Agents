"""Add two sample agents so the Agents screen and the Playground are not empty.

Run from the backend folder AFTER scripts.seed_registry (safe to run again):
    python -m scripts.seed_agents
"""

import asyncio

from sqlalchemy import select

from app.db.models import Agent, LLMModel, Provider
from app.db.session import SessionLocal

SAMPLES = [
    {
        "name": "General Assistant",
        "description": "Answers general questions in short, clear sentences",
        "system_prompt": (
            "You are a helpful assistant. You have tools and you must use them when they fit. "
            "For any date or time question, call get_current_time (use Asia/Karachi if no place is given). "
            "For any maths, call calculator. To count words, call word_count. "
            "Never say you cannot know the time. Answer clearly and briefly."
        ),
        "capabilities": ["general", "qa"],
        "main": "ollama",
        "fallback": "gemini",
    },
    {
        "name": "Code Reviewer",
        "description": "Reviews code and points out bugs and style problems",
        "system_prompt": (
            "You are a careful code reviewer. List bugs first, then style problems. "
            "Keep each point short and suggest a fix."
        ),
        "capabilities": ["coding", "review"],
        "main": "gemini",
        "fallback": "ollama",
    },
]


async def first_model_of(session, provider_name: str) -> LLMModel | None:
    stmt = (
        select(LLMModel)
        .join(Provider)
        .where(Provider.name == provider_name, LLMModel.is_enabled.is_(True))
        .order_by(LLMModel.created_at)
    )
    return await session.scalar(stmt)


async def main() -> None:
    async with SessionLocal() as session:
        for sample in SAMPLES:
            if await session.scalar(select(Agent).where(Agent.name == sample["name"])):
                print(f"Agent {sample['name']} already exists")
                continue
            main_model = await first_model_of(session, sample["main"])
            fallback = await first_model_of(session, sample["fallback"])
            if main_model is None:
                print(f"No {sample['main']} model found. Run python -m scripts.seed_registry first")
                continue
            session.add(
                Agent(
                    name=sample["name"],
                    description=sample["description"],
                    system_prompt=sample["system_prompt"],
                    capabilities=sample["capabilities"],
                    model_id=main_model.id,
                    fallback_model_id=fallback.id if fallback else None,
                )
            )
            print(f"Added agent {sample['name']} using {main_model.model_name}")
        await session.commit()
    print("Done. Try GET /agents at http://localhost:8000/docs")


if __name__ == "__main__":
    asyncio.run(main())
