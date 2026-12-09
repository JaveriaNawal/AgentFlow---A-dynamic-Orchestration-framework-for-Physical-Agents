"""Connect the orchestration engine to the database.

- Loads the active agents with their cost and average latency.
- Picks the planner model (the one asked for, else Gemini, else any model).
- Saves one parent run (mode "orchestrated", or "workflow" for saved workflows) with a step for the plan, the
  assignments, every task and the final answer.
- Runs every task as a normal agent run (mode "orchestrated_task") in its own
  database session, so tasks in the same layer can run at the same time.
"""

import asyncio
import dataclasses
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
from app.db.models import Agent, AgentGroup, LLMModel, Provider, Run, RunStep, Workflow
from app.groups.plans import Member, fixed_group_plan
from app.db.session import SessionLocal
from app.llm.adapter import ProviderConfig, chat_with
from app.llm.resilience import with_fallbacks
from app.orchestrator.assigner import AgentProfile
from app.orchestrator.engine import OrchestratorDeps, TaskOutcome, orchestrate, run_saved_plan, tool_fact
from app.workflows.format import WorkflowError, WorkflowGraph, compile_workflow

Listener = Callable[[str, dict], Awaitable[None]]  # gets live events: run_started, plan, task_started ...
SAVED_STEPS = ("plan", "assign", "task", "aggregate")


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


async def local_backup_configs(session: AsyncSession, planner: LLMModel) -> list[ProviderConfig]:
    """A local model to plan with when the cloud planner keeps failing (Ollama first, then vLLM)."""
    if planner.provider.name in ("ollama", "vllm"):
        return []
    for provider in ("ollama", "vllm"):
        model = await session.scalar(
            select(LLMModel)
            .join(Provider)
            .options(selectinload(LLMModel.provider))
            .where(LLMModel.is_enabled.is_(True), Provider.is_enabled.is_(True), Provider.name == provider)
            .order_by(LLMModel.created_at)
        )
        if model:
            return [ProviderConfig(
                name=model.provider.name,
                base_url=model.provider.base_url,
                model=model.model_name,
                api_key=_api_key_for(model.provider),
            )]
    return []


async def _run_with_engine(
    session: AsyncSession,
    request: str,
    mode: str,
    agents: list[AgentProfile],
    planner_model_id: uuid.UUID | None,
    max_tasks: int,
    user_id: uuid.UUID | None,
    engine: Callable[[OrchestratorDeps], Awaitable[dict]],
    listener: Listener | None = None,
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

    async def tell(kind: str, data: dict) -> None:
        if listener is None:
            return
        try:
            await listener(kind, data)
        except Exception:  # a broken listener must never stop the run
            pass

    await tell("run_started", {"run_id": str(run_id), "mode": mode, "input": request})

    async def save_event(kind: str, data: dict) -> None:
        if kind not in SAVED_STEPS:  # for example task_started: live only
            await tell(kind, data)
            return
        async with save_lock:
            await _save(kind, data)
            index = step_index
        await tell(kind, {"step_index": index, **data})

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

    backup_cfgs = await local_backup_configs(session, planner)

    async def plan_model(messages):
        # Retries on 429, 5xx and timeouts, then a local model if the planner still fails.
        calls = [
            (lambda cfg=cfg: chat_with(cfg, messages, temperature=0.1, max_tokens=1024))
            for cfg in [planner_cfg, *backup_cfgs]
        ]
        return await with_fallbacks(calls)

    async def run_task(agent_id: uuid.UUID, prompt: str) -> TaskOutcome:
        async with SessionLocal() as task_session:  # own session: tasks may run in parallel
            child_id = await run_single_agent(
                task_session, agent_id, prompt, user_id=user_id, mode="orchestrated_task"
            )
            child = await task_session.get(Run, child_id)
            tool_steps = (
                await task_session.scalars(
                    select(RunStep)
                    .where(RunStep.run_id == child_id, RunStep.step_type == "tool_call",
                           RunStep.status == "succeeded")
                    .order_by(RunStep.step_index)
                )
            ).all()
            return TaskOutcome(
                ok=child.status == "succeeded",
                answer=child.output,
                error=child.error,
                run_id=child_id,
                latency_ms=child.latency_ms,
                prompt_tokens=child.prompt_tokens or 0,
                completion_tokens=child.completion_tokens or 0,
                tool_facts=[tool_fact(step.input, step.output) for step in tool_steps],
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
    listener: Listener | None = None,
) -> uuid.UUID:
    """Plan, assign, run and combine. Returns the id of the parent run."""
    agents = await load_agent_profiles(session)
    if not agents:
        raise HTTPException(status_code=400, detail="There are no active agents to orchestrate")
    return await _run_with_engine(
        session, request, "orchestrated", agents, planner_model_id, max_tasks, user_id,
        engine=lambda deps: orchestrate(request, deps), listener=listener,
    )


async def run_workflow(
    session: AsyncSession,
    workflow: Workflow,
    request: str,
    planner_model_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    listener: Listener | None = None,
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
        listener=listener,
    )


async def run_group(
    session: AsyncSession,
    group: AgentGroup,
    request: str,
    user_id: uuid.UUID | None = None,
    listener: Listener | None = None,
) -> uuid.UUID:
    """Run an agent group (mode "group"). The group's members must be loaded. Returns the parent run id."""
    profiles = {str(a.id): a for a in await load_agent_profiles(session)}  # active agents only
    member_ids = [str(m.agent_id) for m in group.members]
    if not member_ids:
        raise HTTPException(status_code=400, detail="This group has no members")
    inactive = [mid for mid in member_ids if mid not in profiles]
    if inactive:
        raise HTTPException(status_code=400, detail=f"These members are missing or not active: {inactive}")
    roles = {str(m.agent_id): m.role or "" for m in group.members}
    source = {"group_id": str(group.id), "group_name": group.name, "coordination": group.coordination}

    if group.coordination == "hierarchical":
        lead = await session.get(Agent, group.lead_agent_id) if group.lead_agent_id else None
        if lead is None or lead.status != "active":
            raise HTTPException(status_code=400, detail="A hierarchical group needs an active lead agent")
        # The lead plans and combines with its own model, choosing only among the members.
        members = [
            dataclasses.replace(
                profiles[mid], description=f"Role in this team: {roles[mid]}. {profiles[mid].description}".strip()
            )
            if roles[mid] else profiles[mid]
            for mid in member_ids
        ]
        return await _run_with_engine(
            session, request, "group", members, lead.model_id, len(members), user_id,
            engine=lambda deps: orchestrate(request, deps), listener=listener,
        )

    members = [Member(agent_id=mid, name=profiles[mid].name, role=roles[mid]) for mid in member_ids]
    try:
        group_plan = fixed_group_plan(group.coordination, members)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    names = {mid: profiles[mid].name for mid in member_ids}
    return await _run_with_engine(
        session, request, "group", list(profiles.values()), None, len(members), user_id,
        engine=lambda deps: run_saved_plan(
            request, group_plan.plan, group_plan.agent_for_task, names,
            group_plan.final_task_ids, deps, source=source,
            reason=f"member of the {group.coordination} group {group.name}",
        ),
        listener=listener,
    )
