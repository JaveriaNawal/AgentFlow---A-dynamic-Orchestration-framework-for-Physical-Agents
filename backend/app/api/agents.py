"""Agent registry API: create, list, change and remove agents.

Routes (all under /agents):
    GET    /agents                  list agents (optional ?status=active)
    POST   /agents                  create an agent
    GET    /agents/{id}             one agent
    PATCH  /agents/{id}             change an agent
    DELETE /agents/{id}             remove an agent that has no runs yet

Agents that already have runs cannot be deleted, so history stays complete.
Set their status to "paused" instead.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Agent, LLMModel, Run, RunStep
from app.db.session import get_session
from app.schemas.agents import AgentCreate, AgentOut, AgentUpdate, ModelSummary

router = APIRouter(prefix="/agents", tags=["agents"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Helpers ----------

def _summary(m: LLMModel | None) -> ModelSummary | None:
    if m is None:
        return None
    return ModelSummary(id=m.id, display_name=m.display_name, model_name=m.model_name)


def _agent_out(a: Agent) -> AgentOut:
    return AgentOut(
        id=a.id,
        name=a.name,
        description=a.description,
        system_prompt=a.system_prompt,
        model=_summary(a.model),
        fallback_model=_summary(a.fallback_model),
        capabilities=a.capabilities or [],
        temperature=a.temperature,
        max_tokens=a.max_tokens,
        status=a.status,
        tool_count=len(a.tools),
        created_at=a.created_at,
    )


def _with_links():
    return (
        selectinload(Agent.model),
        selectinload(Agent.fallback_model),
        selectinload(Agent.tools),
    )


async def _get_agent(session: AsyncSession, agent_id: uuid.UUID) -> Agent:
    agent = await session.scalar(select(Agent).options(*_with_links()).where(Agent.id == agent_id))
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


async def _check_model(session: AsyncSession, model_id: uuid.UUID, label: str) -> None:
    model = await session.get(LLMModel, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    if not model.is_enabled:
        raise HTTPException(status_code=400, detail=f"{label} is disabled")


async def _check_name_free(session: AsyncSession, name: str, skip_id: uuid.UUID | None = None) -> None:
    stmt = select(Agent).where(func.lower(Agent.name) == name.lower())
    if skip_id:
        stmt = stmt.where(Agent.id != skip_id)
    if await session.scalar(stmt):
        raise HTTPException(status_code=409, detail=f"An agent called '{name}' already exists")


# ---------- Routes ----------

@router.get("", response_model=list[AgentOut])
async def list_agents(session: SessionDep, status: str | None = None):
    stmt = select(Agent).options(*_with_links()).order_by(Agent.name)
    if status:
        stmt = stmt.where(Agent.status == status)
    rows = await session.scalars(stmt)
    return [_agent_out(a) for a in rows.all()]


@router.post("", response_model=AgentOut, status_code=201)
async def create_agent(body: AgentCreate, session: SessionDep):
    await _check_name_free(session, body.name)
    await _check_model(session, body.model_id, "Main model")
    if body.fallback_model_id:
        if body.fallback_model_id == body.model_id:
            raise HTTPException(status_code=400, detail="Fallback model must differ from the main model")
        await _check_model(session, body.fallback_model_id, "Fallback model")

    agent = Agent(**body.model_dump())
    session.add(agent)
    await session.commit()
    return _agent_out(await _get_agent(session, agent.id))


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: uuid.UUID, session: SessionDep):
    return _agent_out(await _get_agent(session, agent_id))


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: uuid.UUID, body: AgentUpdate, session: SessionDep):
    agent = await _get_agent(session, agent_id)
    changes = body.model_dump(exclude_unset=True)

    if changes.get("name"):
        await _check_name_free(session, changes["name"], skip_id=agent_id)
    if changes.get("model_id"):
        await _check_model(session, changes["model_id"], "Main model")
    if changes.get("fallback_model_id"):
        await _check_model(session, changes["fallback_model_id"], "Fallback model")

    main_id = changes.get("model_id") or agent.model_id
    fallback_id = changes["fallback_model_id"] if "fallback_model_id" in changes else agent.fallback_model_id
    if fallback_id and fallback_id == main_id:
        raise HTTPException(status_code=400, detail="Fallback model must differ from the main model")

    nullable = {"fallback_model_id", "temperature", "max_tokens"}
    for field, value in changes.items():
        if value is not None or field in nullable:
            setattr(agent, field, value)

    await session.commit()
    session.expunge(agent)  # reload so the new model links are shown
    return _agent_out(await _get_agent(session, agent_id))


@router.delete("/{agent_id}", status_code=204)
async def delete_agent(agent_id: uuid.UUID, session: SessionDep):
    agent = await _get_agent(session, agent_id)
    run_count = await session.scalar(select(func.count()).select_from(Run).where(Run.agent_id == agent_id))
    run_count += await session.scalar(
        select(func.count()).select_from(RunStep).where(RunStep.agent_id == agent_id)
    )
    if run_count:
        raise HTTPException(
            status_code=409,
            detail=f"This agent has {run_count} saved runs. Set its status to 'paused' instead",
        )
    await session.delete(agent)
    await session.commit()
    return Response(status_code=204)
