"""Chat with an agent and read saved runs.

Routes:
    POST /agents/{id}/chat     send a message to an agent (runs tools if needed)
    GET  /runs                 latest runs, newest first (optional ?agent_id=&limit=)
    GET  /runs/{id}            one run with all its steps
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.runner import run_single_agent
from app.api.deps import OptionalUser
from app.db.models import Agent, Run
from app.db.session import get_session
from app.schemas.runs import ChatRequest, RunOut, RunStepOut, RunSummary

router = APIRouter(tags=["runs"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _summary_fields(run: Run, agent_name: str | None) -> dict:
    return {
        "id": run.id,
        "agent_id": run.agent_id,
        "agent_name": agent_name,
        "mode": run.mode,
        "input": run.input,
        "output": run.output,
        "status": run.status,
        "prompt_tokens": run.prompt_tokens,
        "completion_tokens": run.completion_tokens,
        "latency_ms": run.latency_ms,
        "error": run.error,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


async def _agent_names(session: AsyncSession, ids: set) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = await session.execute(select(Agent.id, Agent.name).where(Agent.id.in_(ids)))
    return dict(rows.all())


async def _run_out(session: AsyncSession, run_id: uuid.UUID) -> RunOut:
    session.expire_all()  # read fresh values written during the run
    run = await session.scalar(
        select(Run).options(selectinload(Run.steps)).where(Run.id == run_id)
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    names = await _agent_names(session, {run.agent_id})
    return RunOut(
        **_summary_fields(run, names.get(run.agent_id)),
        steps=[
            RunStepOut(
                step_index=s.step_index,
                step_type=s.step_type,
                status=s.status,
                model_id=s.model_id,
                tool_id=s.tool_id,
                input=s.input or {},
                output=s.output or {},
                prompt_tokens=s.prompt_tokens,
                completion_tokens=s.completion_tokens,
                latency_ms=s.latency_ms,
                error=s.error,
            )
            for s in run.steps
        ],
    )


@router.post("/agents/{agent_id}/chat", response_model=RunOut)
async def chat_with_agent(
    agent_id: uuid.UUID, body: ChatRequest, session: SessionDep, user: OptionalUser
):
    run_id = await run_single_agent(
        session,
        agent_id,
        body.message,
        history=[m.model_dump() for m in body.history],
        user_id=user.id if user else None,
    )
    return await _run_out(session, run_id)


@router.get("/runs", response_model=list[RunSummary])
async def list_runs(
    session: SessionDep,
    agent_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    stmt = select(Run).order_by(Run.started_at.desc()).limit(limit)
    if agent_id:
        stmt = stmt.where(Run.agent_id == agent_id)
    runs = (await session.scalars(stmt)).all()
    names = await _agent_names(session, {r.agent_id for r in runs})
    return [RunSummary(**_summary_fields(r, names.get(r.agent_id))) for r in runs]


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: uuid.UUID, session: SessionDep):
    return await _run_out(session, run_id)
