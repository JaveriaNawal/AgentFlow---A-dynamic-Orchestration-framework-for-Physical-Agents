"""Saved workflows API (for the Workflow canvas).

    POST   /workflows/validate     check a graph without saving it (the canvas can show problems)
    GET    /workflows              list workflows
    POST   /workflows              save a new workflow (drafts that cannot run yet are allowed)
    GET    /workflows/{id}         one workflow with its graph
    PATCH  /workflows/{id}         change name, description or graph
    DELETE /workflows/{id}         remove a workflow
    POST   /workflows/{id}/run     run it with a request (mode "workflow")
    POST   /workflows/{id}/run/stream   the same, with live progress as Server Sent Events

The graph format is in docs/workflow-format.md.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OptionalUser
from app.api.orchestrate import read_run
from app.api.runs import _run_out
from app.api.streaming import run_events, sse_response
from app.db.models import Agent, Workflow
from app.db.session import get_session
from app.orchestrator.service import run_workflow
from app.schemas.runs import RunOut
from app.workflows.format import WorkflowError, WorkflowGraph, compile_workflow

router = APIRouter(prefix="/workflows", tags=["workflows"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Shapes ----------

class WorkflowCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    graph: WorkflowGraph = Field(default_factory=WorkflowGraph)


class WorkflowUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    graph: WorkflowGraph | None = None


class ValidationOut(BaseModel):
    valid: bool
    problem: str | None
    layers: list[list[str]]  # agent nodes that run together, in order
    final_node_ids: list[str]


class WorkflowOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    graph: dict
    agent_count: int
    valid: bool
    problem: str | None
    created_at: datetime


class WorkflowRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=1, max_length=8000)
    planner_model_id: uuid.UUID | None = None  # the model that combines the final answers


# ---------- Helpers ----------

async def _validate(session: AsyncSession, graph: WorkflowGraph) -> ValidationOut:
    try:
        compiled = compile_workflow(graph)
    except WorkflowError as exc:
        return ValidationOut(valid=False, problem=str(exc), layers=[], final_node_ids=[])
    ids = {uuid.UUID(a) for a in compiled.agent_for_task.values()}
    rows = await session.execute(select(Agent.id, Agent.status).where(Agent.id.in_(ids)))
    status = dict(rows.all())
    missing = [str(i) for i in ids if i not in status]
    inactive = [str(i) for i, s in status.items() if s != "active"]
    if missing or inactive:
        problem = "Choose another agent: " + ("missing " + ", ".join(missing) if missing else "") + (
            (" not active " + ", ".join(inactive)) if inactive else ""
        )
        return ValidationOut(valid=False, problem=problem.strip(), layers=[], final_node_ids=[])
    return ValidationOut(
        valid=True, problem=None, layers=compiled.plan["layers"], final_node_ids=compiled.final_task_ids
    )


async def _workflow_out(session: AsyncSession, w: Workflow) -> WorkflowOut:
    graph = WorkflowGraph.model_validate(w.graph or {})
    check = await _validate(session, graph)
    return WorkflowOut(
        id=w.id,
        name=w.name,
        description=w.description or "",
        graph=w.graph or {},
        agent_count=sum(1 for n in graph.nodes if n.type == "agent"),
        valid=check.valid,
        problem=check.problem,
        created_at=w.created_at,
    )


async def _get(session: AsyncSession, workflow_id: uuid.UUID) -> Workflow:
    workflow = await session.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workflow


async def _name_free(session: AsyncSession, name: str, skip: uuid.UUID | None = None) -> None:
    stmt = select(Workflow).where(func.lower(Workflow.name) == name.lower())
    if skip:
        stmt = stmt.where(Workflow.id != skip)
    if await session.scalar(stmt):
        raise HTTPException(status_code=409, detail=f"A workflow called '{name}' already exists")


# ---------- Routes ----------

@router.post("/validate", response_model=ValidationOut)
async def validate_workflow(graph: WorkflowGraph, session: SessionDep):
    return await _validate(session, graph)


@router.get("", response_model=list[WorkflowOut])
async def list_workflows(session: SessionDep):
    rows = await session.scalars(select(Workflow).order_by(Workflow.name))
    return [await _workflow_out(session, w) for w in rows.all()]


@router.post("", response_model=WorkflowOut, status_code=201)
async def create_workflow(body: WorkflowCreate, session: SessionDep, user: OptionalUser):
    await _name_free(session, body.name)
    workflow = Workflow(
        name=body.name,
        description=body.description,
        graph=body.graph.model_dump(mode="json"),
        created_by=user.id if user else None,
    )
    session.add(workflow)
    await session.commit()
    await session.refresh(workflow)
    return await _workflow_out(session, workflow)


@router.get("/{workflow_id}", response_model=WorkflowOut)
async def get_workflow(workflow_id: uuid.UUID, session: SessionDep):
    return await _workflow_out(session, await _get(session, workflow_id))


@router.patch("/{workflow_id}", response_model=WorkflowOut)
async def update_workflow(workflow_id: uuid.UUID, body: WorkflowUpdate, session: SessionDep):
    workflow = await _get(session, workflow_id)
    if body.name:
        await _name_free(session, body.name, skip=workflow_id)
        workflow.name = body.name
    if body.description is not None:
        workflow.description = body.description
    if body.graph is not None:
        workflow.graph = body.graph.model_dump(mode="json")
    await session.commit()
    await session.refresh(workflow)
    return await _workflow_out(session, workflow)


@router.delete("/{workflow_id}", status_code=204)
async def delete_workflow(workflow_id: uuid.UUID, session: SessionDep):
    await session.delete(await _get(session, workflow_id))
    await session.commit()
    return Response(status_code=204)


@router.post("/{workflow_id}/run", response_model=RunOut)
async def run_saved_workflow(
    workflow_id: uuid.UUID, body: WorkflowRunRequest, session: SessionDep, user: OptionalUser
):
    workflow = await _get(session, workflow_id)
    run_id = await run_workflow(
        session, workflow, body.request, planner_model_id=body.planner_model_id,
        user_id=user.id if user else None,
    )
    return await _run_out(session, run_id)


@router.post("/{workflow_id}/run/stream")
async def run_saved_workflow_stream(
    workflow_id: uuid.UUID, body: WorkflowRunRequest, session: SessionDep, user: OptionalUser
):
    """Live progress: one event per step, then "done" with the whole run (see app/api/streaming.py)."""
    await _get(session, workflow_id)  # a wrong id still gives a normal 404
    user_id = user.id if user else None

    async def start(run_session, listener):
        workflow = await _get(run_session, workflow_id)
        return await run_workflow(
            run_session, workflow, body.request, planner_model_id=body.planner_model_id,
            user_id=user_id, listener=listener,
        )

    return sse_response(run_events(start, read_run))
