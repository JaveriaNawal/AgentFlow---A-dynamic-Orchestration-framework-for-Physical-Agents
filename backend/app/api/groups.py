"""Agent groups API (for the Agent Groups screen).

    GET    /agent-groups              list groups
    POST   /agent-groups              create a group with its members
    GET    /agent-groups/{id}         one group
    PATCH  /agent-groups/{id}         change a group (sending members replaces the list)
    DELETE /agent-groups/{id}         remove a group (its agents stay)
    POST   /agent-groups/{id}/run     run the group on a request (mode "group")
    POST   /agent-groups/{id}/run/stream   the same, with live progress as Server Sent Events

Coordination: sequential (in order), parallel (at the same time) or
hierarchical (the lead agent splits the work among the members).
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import OptionalUser
from app.api.orchestrate import read_run
from app.api.runs import _run_out
from app.api.streaming import run_events, sse_response
from app.db.models import Agent, AgentGroup, AgentGroupMember
from app.db.session import get_session
from app.groups.plans import MAX_MEMBERS
from app.orchestrator.service import run_group
from app.schemas.runs import RunOut

router = APIRouter(prefix="/agent-groups", tags=["agent groups"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
Coordination = Literal["sequential", "parallel", "hierarchical"]


# ---------- Shapes ----------

class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: uuid.UUID
    role: str = Field(default="", max_length=1000)


def _check_members(members: list[MemberIn] | None) -> None:
    if members is None:
        return
    ids = [m.agent_id for m in members]
    if len(set(ids)) != len(ids):
        raise ValueError("An agent can be in a group only once")


class GroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    coordination: Coordination = "sequential"
    lead_agent_id: uuid.UUID | None = None
    members: list[MemberIn] = Field(min_length=1, max_length=MAX_MEMBERS)  # in order

    @model_validator(mode="after")
    def _rules(self):
        _check_members(self.members)
        if self.coordination == "hierarchical" and not self.lead_agent_id:
            raise ValueError("A hierarchical group needs a lead_agent_id")
        return self


class GroupUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    coordination: Coordination | None = None
    lead_agent_id: uuid.UUID | None = None
    members: list[MemberIn] | None = Field(default=None, min_length=1, max_length=MAX_MEMBERS)

    @model_validator(mode="after")
    def _rules(self):
        _check_members(self.members)
        return self


class AgentRef(BaseModel):
    id: uuid.UUID
    name: str
    status: str


class MemberOut(BaseModel):
    agent_id: uuid.UUID
    name: str
    status: str
    role: str
    position: int


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    coordination: str
    lead_agent: AgentRef | None
    members: list[MemberOut]
    created_at: datetime


class GroupRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=1, max_length=8000)


# ---------- Helpers ----------

async def _agents_by_id(session: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, Agent]:
    if not ids:
        return {}
    rows = await session.scalars(select(Agent).where(Agent.id.in_(ids)))
    return {a.id: a for a in rows.all()}


async def _group_out(session: AsyncSession, g: AgentGroup) -> GroupOut:
    agents = await _agents_by_id(session, {m.agent_id for m in g.members} | ({g.lead_agent_id} - {None}))
    lead = agents.get(g.lead_agent_id) if g.lead_agent_id else None
    return GroupOut(
        id=g.id,
        name=g.name,
        description=g.description or "",
        coordination=g.coordination,
        lead_agent=AgentRef(id=lead.id, name=lead.name, status=lead.status) if lead else None,
        members=[
            MemberOut(
                agent_id=m.agent_id,
                name=agents[m.agent_id].name if m.agent_id in agents else "deleted agent",
                status=agents[m.agent_id].status if m.agent_id in agents else "missing",
                role=m.role or "",
                position=m.position,
            )
            for m in g.members
        ],
        created_at=g.created_at,
    )


async def _get(session: AsyncSession, group_id: uuid.UUID) -> AgentGroup:
    group = await session.scalar(
        select(AgentGroup).options(selectinload(AgentGroup.members)).where(AgentGroup.id == group_id)
    )
    if group is None:
        raise HTTPException(status_code=404, detail="Agent group not found")
    return group


async def _check_agents_exist(session: AsyncSession, ids: set[uuid.UUID]) -> None:
    found = await _agents_by_id(session, ids)
    missing = sorted(str(i) for i in ids - set(found))
    if missing:
        raise HTTPException(status_code=404, detail=f"Agents not found: {missing}")


async def _name_free(session: AsyncSession, name: str, skip: uuid.UUID | None = None) -> None:
    stmt = select(AgentGroup).where(func.lower(AgentGroup.name) == name.lower())
    if skip:
        stmt = stmt.where(AgentGroup.id != skip)
    if await session.scalar(stmt):
        raise HTTPException(status_code=409, detail=f"A group called '{name}' already exists")


def _members(items: list[MemberIn]) -> list[AgentGroupMember]:
    return [AgentGroupMember(agent_id=m.agent_id, role=m.role, position=i) for i, m in enumerate(items)]


# ---------- Routes ----------

@router.get("", response_model=list[GroupOut])
async def list_groups(session: SessionDep):
    rows = await session.scalars(
        select(AgentGroup).options(selectinload(AgentGroup.members)).order_by(AgentGroup.name)
    )
    return [await _group_out(session, g) for g in rows.all()]


@router.post("", response_model=GroupOut, status_code=201)
async def create_group(body: GroupCreate, session: SessionDep, user: OptionalUser):
    await _name_free(session, body.name)
    await _check_agents_exist(session, {m.agent_id for m in body.members} | ({body.lead_agent_id} - {None}))
    group = AgentGroup(
        name=body.name,
        description=body.description,
        coordination=body.coordination,
        lead_agent_id=body.lead_agent_id,
        created_by=user.id if user else None,
        members=_members(body.members),
    )
    session.add(group)
    await session.commit()
    session.expunge(group)
    return await _group_out(session, await _get(session, group.id))


@router.get("/{group_id}", response_model=GroupOut)
async def get_group(group_id: uuid.UUID, session: SessionDep):
    return await _group_out(session, await _get(session, group_id))


@router.patch("/{group_id}", response_model=GroupOut)
async def update_group(group_id: uuid.UUID, body: GroupUpdate, session: SessionDep):
    group = await _get(session, group_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        await _name_free(session, changes["name"], skip=group_id)
        group.name = changes["name"]
    if "description" in changes and changes["description"] is not None:
        group.description = changes["description"]
    if changes.get("coordination"):
        group.coordination = changes["coordination"]
    if "lead_agent_id" in changes:
        if changes["lead_agent_id"]:
            await _check_agents_exist(session, {changes["lead_agent_id"]})
        group.lead_agent_id = changes["lead_agent_id"]
    if body.members is not None:
        await _check_agents_exist(session, {m.agent_id for m in body.members})
        group.members.clear()
        await session.flush()  # remove old member rows before adding the new list
        group.members.extend(_members(body.members))
    if group.coordination == "hierarchical" and not group.lead_agent_id:
        raise HTTPException(status_code=400, detail="A hierarchical group needs a lead agent")
    await session.commit()
    session.expunge(group)
    return await _group_out(session, await _get(session, group_id))


@router.delete("/{group_id}", status_code=204)
async def delete_group(group_id: uuid.UUID, session: SessionDep):
    await session.delete(await _get(session, group_id))
    await session.commit()
    return Response(status_code=204)


@router.post("/{group_id}/run", response_model=RunOut)
async def run_agent_group(group_id: uuid.UUID, body: GroupRunRequest, session: SessionDep, user: OptionalUser):
    group = await _get(session, group_id)
    run_id = await run_group(session, group, body.request, user_id=user.id if user else None)
    return await _run_out(session, run_id)


@router.post("/{group_id}/run/stream")
async def run_agent_group_stream(
    group_id: uuid.UUID, body: GroupRunRequest, session: SessionDep, user: OptionalUser
):
    """Live progress: one event per step, then "done" with the whole run (see app/api/streaming.py)."""
    await _get(session, group_id)  # a wrong id still gives a normal 404
    user_id = user.id if user else None

    async def start(run_session, listener):
        group = await _get(run_session, group_id)
        return await run_group(run_session, group, body.request, user_id=user_id, listener=listener)

    return sse_response(run_events(start, read_run))
