"""Connect the orchestration engine to the database.

- Loads the active agents with their cost and average latency.
- Picks the planner model (the one asked for, else Gemini, else any model).
- Saves one parent run (mode "orchestrated", or "workflow" for saved workflows) with a step for the plan, the
  assignments, every task and the final answer.
- Runs every task as a normal agent run (mode "orchestrated_task") in its own
  database session, so tasks in the same layer can run at the same time.
"""

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.runner import run_single_agent
from app.api.registry import _api_key_for
from app.db.models import Agent, LLMModel, Provider, Run, RunStep, Workflow
from app.db.session import SessionLocal
from app.llm.adapter import ProviderConfig, chat_with
from app.orchestrator.assigner import AgentProfile
from app.orchestrator.engine import OrchestratorDeps, TaskOutcome, orchestrate, run_saved_plan
from app.workflows.format import WorkflowError, WorkflowGraph, compile_workflow


async def load_agent_profiles(session: AsyncSession) -> list[AgentProfile]:
    agents = (
        await session.scalars(
            select(Agent)
            .options(selectinload(Agent.model), selectinload(Agent.tools))
            .where(Agent.status == "active")
        )
    ).all()
    latency_rows = await session.execute(
        select(Run.agent_id, func.avg(Run.latency_ms))
        .where(Run.status == "succeeded", Run.agent_id.is_not(None))
        .group_by(Run.agent_id)
    )
    avg_latency = {agent_id: float(avg) for agent_id, avg in latency_rows.all()}
    return [
        AgentProfile(
            id=a.id,
            name=a.name,
            capabilities=list(a.capabilities or []),
            description=a.description or "",
            cost_per_1m=float((a.model.cost_input_per_1m or 0) + (a.model.cost_output_per_1m or 0)),
            avg_latency_ms=avg_latency.get(a.id),
            tools=[t.name for t in a.tools if t.is_enabled],
        )
        for a in agents
    ]


async def pick_planner_model(session: AsyncSession, model_id: uuid.UUID | None) -> LLMModel:
    stmt = (
        select(LLMModel)
        .join(Provider)
        .options(selectinload(LLMModel.provider))
        .where(LLMModel.is_enabled.is_(True), Provider.is_enabled.is_(True))
    )
    if model_id:
        model = await session.scalar(stmt.where(LLMModel.id == model_id))
        if model is None:
            raise HTTPException(status_code=404, detail="Planner model not found or disabled")
        return model
    for provider in ("gemini", "openai", "ollama", "vllm"):  # good JSON planners first
        model = await session.scalar(stmt.where(Provider.name == provider).order_by(LLMModel.created_at))
        if model:
            return model
    raise HTTPException(status_code=400, detail="No enabled model can act as the planner")


async def _run_with_engine(
    session: AsyncSession,
    request: str,
    mode: str,
    agents: list[AgentProfile],
    planner_model_id: uuid.UUID | None,
    max_tasks: int,
    user_id: uuid.UUID | None,
    engine: Callable[[OrchestratorDeps], Awaitable[dict]],
) -> uuid.UUID:
    """Save a parent run, run the engine with real models and agents, then finish the run."""
    planner = await pick_planner_model(session, planner_model_id)
    planner_cfg = ProviderConfig(
        name=planner.provider.name,
        base_url=planner.provider.base_url,
        model=planner.model_name,
        api_key=_api_key_for(planner.provider),
    )

    run = Run(user_id=user_id, mode=mode, input=request, status="running")
    session.add(run)
    await session.commit()
    run_id = run.id
    step_index = 0
    save_lock = asyncio.Lock()  # parallel tasks must not use the session at the same time

    async def save_event(kind: str, data: dict) -> None:
        async with save_lock:
            await _save(kind, data)

    async def _save(kind: str, data: dict) -> None:
        nonlocal step_index
        step_index += 1
        ok = not data.get("error") and data.get("ok", True)
        session.add(
            RunStep(
                run_id=run_id,
                step_index=step_index,
                step_type=kind,  # plan, assign, task or aggregate
                agent_id=None,
                model_id=planner.id if kind in ("plan", "aggregate") else None,
                input={"request": request} if kind == "plan" else {},
                output=data,
                status="succeeded" if ok else "failed",
                prompt_tokens=data.get("prompt_tokens"),
                completion_tokens=data.get("completion_tokens"),
                latency_ms=int(data.get("latency_ms") or 0),
                error=data.get("error"),
            )
        )
        await session.commit()

    async def plan_model(messages):
        return await chat_with(planner_cfg, messages, temperature=0.1, max_tokens=1024)

    async def run_task(agent_id: uuid.UUID, prompt: str) -> TaskOutcome:
        async with SessionLocal() as task_session:  # own session: tasks may run in parallel
            child_id = await run_single_agent(
                task_session, agent_id, prompt, user_id=user_id, mode="orchestrated_task"
            )
            child = await task_session.get(Run, child_id)
            return TaskOutcome(
                ok=child.status == "succeeded",
                answer=child.output,
                error=child.error,
                run_id=child_id,
                latency_ms=child.latency_ms,
                prompt_tokens=child.prompt_tokens or 0,
                completion_tokens=child.completion_tokens or 0,
            )

    deps = OrchestratorDeps(
        agents=agents,
        plan_model=plan_model,
        run_task=run_task,
        on_event=save_event,
        max_tasks=max_tasks,
    )
    start = time.perf_counter()
    try:
        state = await engine(deps)
        answer, error = state.get("answer"), state.get("error")
    except Exception as exc:  # keep a record even if the engine itself breaks
        answer, error = None, f"{exc.__class__.__name__}: {exc}"

    run = await session.get(Run, run_id)
    run.status = "succeeded" if answer and not error else "failed"
    run.output, run.error = answer, error
    run.prompt_tokens = deps.usage["prompt_tokens"]
    run.completion_tokens = deps.usage["completion_tokens"]
    run.latency_ms = int((time.perf_counter() - start) * 1000)
    run.finished_at = datetime.now(UTC)
    await session.commit()
    return run_id


async def run_orchestration(
    session: AsyncSession,
    request: str,
    planner_model_id: uuid.UUID | None = None,
    max_tasks: int = 6,
    user_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Plan, assign, run and combine. Returns the id of the parent run."""
    agents = await load_agent_profiles(session)
    if not agents:
        raise HTTPException(status_code=400, detail="There are no active agents to orchestrate")
    return await _run_with_engine(
        session, request, "orchestrated", agents, planner_model_id, max_tasks, user_id,
        engine=lambda deps: orchestrate(request, deps),
    )


async def run_workflow(
    session: AsyncSession,
    workflow: Workflow,
    request: str,
    planner_model_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Run a saved workflow: its tasks and agents are fixed, no planner. Returns the parent run id."""
    try:
        compiled = compile_workflow(WorkflowGraph.model_validate(workflow.graph or {}))
    except (WorkflowError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"This workflow cannot run: {exc}") from exc

    agents = await load_agent_profiles(session)
    names = {str(a.id): a.name for a in agents}  # only active agents
    inactive = sorted({aid for aid in compiled.agent_for_task.values() if aid not in names})
    if inactive:
        raise HTTPException(status_code=400, detail=f"These agents are missing or not active: {inactive}")

    return await _run_with_engine(
        session, request, "workflow", agents, planner_model_id, len(compiled.agent_for_task), user_id,
        engine=lambda deps: run_saved_plan(
            request,
            compiled.plan,
            compiled.agent_for_task,
            names,
            compiled.final_task_ids,
            deps,
            source={"workflow_id": str(workflow.id), "workflow_name": workflow.name},
        ),
    )
