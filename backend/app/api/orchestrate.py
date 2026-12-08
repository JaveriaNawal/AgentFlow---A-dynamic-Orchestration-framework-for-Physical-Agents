"""Orchestrator API.

    POST /orchestrate          plan a request, give each task to the best agent, run and combine
    POST /orchestrate/stream   the same, with live progress as Server Sent Events

The answer is the saved parent run with its steps: plan, assign, one step per
task (each with the run_id of the agent run that did it) and aggregate.
Read it again later with GET /runs/{run_id}.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OptionalUser
from app.api.runs import _run_out
from app.api.streaming import run_events, sse_response
from app.db.session import get_session
from app.orchestrator.plan import MAX_TASKS
from app.orchestrator.service import run_orchestration
from app.schemas.runs import RunOut

router = APIRouter(tags=["orchestrator"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class OrchestrateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=3, max_length=8000)
    planner_model_id: uuid.UUID | None = None  # empty: Gemini first, then any enabled model
    max_tasks: int = Field(default=6, ge=1, le=MAX_TASKS)


@router.post("/orchestrate", response_model=RunOut)
async def orchestrate_request(body: OrchestrateRequest, session: SessionDep, user: OptionalUser):
    run_id = await run_orchestration(
        session,
        body.request,
        planner_model_id=body.planner_model_id,
        max_tasks=body.max_tasks,
        user_id=user.id if user else None,
    )
    return await _run_out(session, run_id)


async def read_run(session: AsyncSession, run_id: uuid.UUID) -> dict:
    return (await _run_out(session, run_id)).model_dump(mode="json")


@router.post("/orchestrate/stream")
async def orchestrate_request_stream(body: OrchestrateRequest, user: OptionalUser):
    """Live progress: one event per step, then "done" with the whole run (see app/api/streaming.py)."""
    user_id = user.id if user else None

    async def start(session, listener):
        return await run_orchestration(
            session, body.request, planner_model_id=body.planner_model_id,
            max_tasks=body.max_tasks, user_id=user_id, listener=listener,
        )

    return sse_response(run_events(start, read_run))
