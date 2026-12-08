"""Single agent runner: chat with one saved agent and save the run.

It loads the agent with its models and tools, runs the agent loop and saves
the run plus every step (model calls and tool calls) with tokens and latency.
"""

import time
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.loop import ModelChoice, StepRecord, run_agent_loop
from app.api.registry import _api_key_for
from app.db.models import Agent, LLMModel, Run, RunStep, Tool
from app.llm.adapter import ProviderConfig, chat_with
from app.tools.executor import ToolResult, execute_tool
from app.tools.specs import build_tool_specs


def _tool_definition(tool: Tool) -> dict:
    """A saved tool in the format models understand (OpenAI function tools)."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.input_schema or {"type": "object", "properties": {}},
        },
    }


def _model_choice(agent: Agent, model: LLMModel) -> ModelChoice:
    cfg = ProviderConfig(
        name=model.provider.name,
        base_url=model.provider.base_url,
        model=model.model_name,
        api_key=_api_key_for(model.provider),
    )
    temperature = agent.temperature if agent.temperature is not None else model.default_temperature
    max_tokens = agent.max_tokens or model.default_max_tokens

    async def call(messages, tools):
        return await chat_with(
            cfg, messages, temperature=temperature, max_tokens=max_tokens, tools=tools
        )

    return ModelChoice(label=f"{model.provider.name}/{model.model_name}", model_id=model.id, call=call)


async def _load_agent(session: AsyncSession, agent_id: uuid.UUID) -> Agent:
    agent = await session.scalar(
        select(Agent)
        .options(
            selectinload(Agent.model).selectinload(LLMModel.provider),
            selectinload(Agent.fallback_model).selectinload(LLMModel.provider),
            selectinload(Agent.tools),
        )
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.status != "active":
        raise HTTPException(status_code=400, detail=f"Agent is {agent.status}, not active")
    return agent


async def run_single_agent(
    session: AsyncSession,
    agent_id: uuid.UUID,
    message: str,
    history: list[dict] | None = None,
    user_id: uuid.UUID | None = None,
    mode: str = "single_agent",
) -> uuid.UUID:
    """Run one chat turn with an agent. Returns the id of the saved run.

    The orchestrator also uses this for each task, with mode="orchestrated_task".
    """
    agent = await _load_agent(session, agent_id)

    # ---- Models: main first, then the fallback ----
    models = []
    for model in (agent.model, agent.fallback_model):
        if model is not None and model.is_enabled and model.provider.is_enabled:
            try:
                models.append(_model_choice(agent, model))
            except HTTPException:
                pass  # for example no API key: skip this model
    if not models:
        raise HTTPException(status_code=400, detail="This agent has no usable model")

    # ---- Tools the agent may use (built in, http and MCP tools) ----
    enabled = [t for t in agent.tools if t.is_enabled]
    specs = await build_tool_specs(session, enabled)
    tools = {t.name: t for t in enabled if t.name in specs}

    async def run_tool(name: str, arguments: dict) -> ToolResult:
        spec = specs.get(name)
        if spec is None:
            return ToolResult(tool=name, ok=False, error=f"Tool '{name}' is not allowed for this agent")
        return await execute_tool(spec, arguments)

    # ---- Conversation ----
    messages: list[dict] = []
    if agent.system_prompt:
        messages.append({"role": "system", "content": agent.system_prompt})
    for item in (history or [])[-20:]:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": message})

    # ---- Save the run first, so a crash still leaves a record ----
    run = Run(
        user_id=user_id,
        agent_id=agent.id,
        mode=mode,
        input=message,
        status="running",
    )
    session.add(run)
    await session.commit()
    run_id = run.id

    step_index = 0

    async def save_step(step: StepRecord) -> None:
        nonlocal step_index
        step_index += 1
        session.add(
            RunStep(
                run_id=run_id,
                step_index=step_index,
                step_type=step.step_type,
                agent_id=agent.id,
                model_id=step.model_id,
                tool_id=tools[step.tool_name].id if step.tool_name in tools else None,
                input=step.input,
                output=step.output,
                status=step.status,
                prompt_tokens=step.prompt_tokens,
                completion_tokens=step.completion_tokens,
                latency_ms=step.latency_ms,
                error=step.error,
            )
        )
        await session.commit()

    start = time.perf_counter()
    outcome = await run_agent_loop(
        messages=messages,
        models=models,
        tools=[_tool_definition(t) for t in tools.values()],
        run_tool=run_tool,
        on_step=save_step,
    )

    run = await session.get(Run, run_id)
    run.status = "succeeded" if outcome.ok else "failed"
    run.output = outcome.answer
    run.error = outcome.error
    run.prompt_tokens = outcome.prompt_tokens
    run.completion_tokens = outcome.completion_tokens
    run.latency_ms = int((time.perf_counter() - start) * 1000)
    run.finished_at = datetime.now(UTC)
    await session.commit()
    return run_id
