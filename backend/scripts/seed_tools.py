"""Register the built in tools and give the 3 agent tools to the General Assistant.

wait_seconds is registered too, but only for testing timeouts, so no agent gets it.

Run from the backend folder AFTER scripts.seed_agents (safe to run again):
    python -m scripts.seed_tools
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Agent, Tool
from app.db.session import SessionLocal
from app.tools.builtin import AGENT_DEFAULT_TOOLS, BUILTIN_TOOLS


async def main() -> None:
    async with SessionLocal() as session:
        tools = []
        for builtin in BUILTIN_TOOLS.values():
            tool = await session.scalar(select(Tool).where(Tool.name == builtin.name))
            if tool is None:
                tool = Tool(
                    name=builtin.name,
                    description=builtin.description,
                    source="builtin",
                    input_schema=builtin.input_schema,
                    config={"function": builtin.name},
                    timeout_seconds=10,
                )
                session.add(tool)
                print(f"Added tool {builtin.name}")
            else:
                print(f"Tool {builtin.name} already exists")
            tools.append(tool)
        await session.flush()

        agent = await session.scalar(
            select(Agent).options(selectinload(Agent.tools)).where(Agent.name == "General Assistant")
        )
        if agent is None:
            print("Agent 'General Assistant' not found. Run python -m scripts.seed_agents first")
        else:
            for tool in tools:
                if tool.name in AGENT_DEFAULT_TOOLS and tool not in agent.tools:
                    agent.tools.append(tool)
            print(f"General Assistant may now use: {', '.join(t.name for t in agent.tools)}")
        await session.commit()
    print("Done. Try GET /tools at http://localhost:8000/docs")


if __name__ == "__main__":
    asyncio.run(main())
