"""Tool registry API: save tools and choose which agent may use which tool.

Routes:
    GET    /tools/builtins            built in functions you can register as tools
    GET    /tools                     list tools
    POST   /tools                     add a tool
    GET    /tools/{id}                one tool
    PATCH  /tools/{id}                change a tool or disable it
    DELETE /tools/{id}                remove a tool that no run has used yet
    POST   /tools/{id}/run            run a tool once with given inputs
    GET    /agents/{id}/tools         tools an agent may use
    PUT    /agents/{id}/tools         replace the list of tools an agent may use
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Agent, RunStep, Tool
from app.db.session import get_session
from app.schemas.tools import (
    AgentName,
    AgentToolsOut,
    AgentToolsUpdate,
    BuiltinToolOut,
    ToolCreate,
    ToolOut,
    ToolRunOut,
    ToolRunRequest,
    ToolUpdate,
    _check_config,
)
from app.tools.builtin import BUILTIN_TOOLS
from app.tools.executor import ToolSpec, execute_tool

router = APIRouter(tags=["tools"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Helpers ----------

def _tool_out(t: Tool) -> ToolOut:
    return ToolOut(
        id=t.id,
        name=t.name,
        description=t.description,
        source=t.source,
        input_schema=t.input_schema or {},
        config=t.config or {},
        timeout_seconds=t.timeout_seconds,
        is_enabled=t.is_enabled,
        agents=[AgentName(id=a.id, name=a.name) for a in t.agents],
        created_at=t.created_at,
    )


async def _get_tool(session: AsyncSession, tool_id: uuid.UUID) -> Tool:
    tool = await session.scalar(
        select(Tool).options(selectinload(Tool.agents)).where(Tool.id == tool_id)
    )
    if tool is None:
        raise HTTPException(status_code=404, detail="Tool not found")
    return tool


async def _get_agent_with_tools(session: AsyncSession, agent_id: uuid.UUID) -> Agent:
    agent = await session.scalar(
        select(Agent)
        .options(selectinload(Agent.tools).selectinload(Tool.agents))
        .where(Agent.id == agent_id)
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


# ---------- Tools ----------

@router.get("/tools/builtins", response_model=list[BuiltinToolOut])
async def list_builtin_functions():
    return [
        BuiltinToolOut(name=t.name, description=t.description, input_schema=t.input_schema)
        for t in BUILTIN_TOOLS.values()
    ]


@router.get("/tools", response_model=list[ToolOut])
async def list_tools(session: SessionDep):
    rows = await session.scalars(select(Tool).options(selectinload(Tool.agents)).order_by(Tool.name))
    return [_tool_out(t) for t in rows.all()]


@router.post("/tools", response_model=ToolOut, status_code=201)
async def create_tool(body: ToolCreate, session: SessionDep):
    if await session.scalar(select(Tool).where(func.lower(Tool.name) == body.name.lower())):
        raise HTTPException(status_code=409, detail=f"A tool called '{body.name}' already exists")
    tool = Tool(**body.model_dump())
    session.add(tool)
    await session.commit()
    return _tool_out(await _get_tool(session, tool.id))


@router.get("/tools/{tool_id}", response_model=ToolOut)
async def get_tool(tool_id: uuid.UUID, session: SessionDep):
    return _tool_out(await _get_tool(session, tool_id))


@router.patch("/tools/{tool_id}", response_model=ToolOut)
async def update_tool(tool_id: uuid.UUID, body: ToolUpdate, session: SessionDep):
    tool = await _get_tool(session, tool_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if "config" in changes:
        try:
            _check_config(tool.source, changes["config"])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    for field, value in changes.items():
        setattr(tool, field, value)
    await session.commit()
    session.expunge(tool)
    return _tool_out(await _get_tool(session, tool_id))


def tool_spec(tool: Tool) -> ToolSpec:
    """Copy a tools table row into what the executor needs."""
    return ToolSpec(
        name=tool.name,
        source=tool.source,
        input_schema=tool.input_schema or {},
        config=tool.config or {},
        timeout_seconds=tool.timeout_seconds,
    )


@router.post("/tools/{tool_id}/run", response_model=ToolRunOut)
async def run_tool(tool_id: uuid.UUID, body: ToolRunRequest, session: SessionDep):
    """Run a tool once with the given inputs (for testing tools by hand)."""
    tool = await _get_tool(session, tool_id)
    if not tool.is_enabled:
        raise HTTPException(status_code=400, detail="This tool is disabled")
    result = await execute_tool(tool_spec(tool), body.arguments)
    return result.to_dict()


@router.delete("/tools/{tool_id}", status_code=204)
async def delete_tool(tool_id: uuid.UUID, session: SessionDep):
    tool = await _get_tool(session, tool_id)
    used = await session.scalar(
        select(func.count()).select_from(RunStep).where(RunStep.tool_id == tool_id)
    )
    if used:
        raise HTTPException(
            status_code=409,
            detail=f"This tool was used in {used} run steps. Disable it with is_enabled = false instead",
        )
    await session.delete(tool)
    await session.commit()
    return Response(status_code=204)


# ---------- Which agent may use which tool ----------

@router.get("/agents/{agent_id}/tools", response_model=AgentToolsOut)
async def get_agent_tools(agent_id: uuid.UUID, session: SessionDep):
    agent = await _get_agent_with_tools(session, agent_id)
    return AgentToolsOut(agent_id=agent.id, agent_name=agent.name, tools=[_tool_out(t) for t in agent.tools])


@router.put("/agents/{agent_id}/tools", response_model=AgentToolsOut)
async def set_agent_tools(agent_id: uuid.UUID, body: AgentToolsUpdate, session: SessionDep):
    agent = await _get_agent_with_tools(session, agent_id)
    wanted = list(dict.fromkeys(body.tool_ids))  # remove duplicates, keep order
    tools = []
    if wanted:
        rows = await session.scalars(select(Tool).where(Tool.id.in_(wanted)))
        tools = rows.all()
        missing = set(wanted) - {t.id for t in tools}
        if missing:
            raise HTTPException(status_code=404, detail=f"Tools not found: {sorted(map(str, missing))}")
    agent.tools = list(tools)
    await session.commit()
    session.expunge_all()
    agent = await _get_agent_with_tools(session, agent_id)
    return AgentToolsOut(agent_id=agent.id, agent_name=agent.name, tools=[_tool_out(t) for t in agent.tools])
