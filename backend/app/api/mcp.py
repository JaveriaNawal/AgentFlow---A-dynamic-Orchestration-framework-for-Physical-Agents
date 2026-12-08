"""MCP servers API: connect MCP servers and add their tools to the tool registry.

Routes (all under /mcp/servers):
    GET    /mcp/servers                   list servers
    POST   /mcp/servers                   add a server, then check it
    GET    /mcp/servers/{id}              one server
    PATCH  /mcp/servers/{id}              change a server
    DELETE /mcp/servers/{id}              remove a server and its unused tools
    POST   /mcp/servers/{id}/check        connect and count its tools (health check)
    POST   /mcp/servers/{id}/discover     save its tools in the tool registry
    GET    /mcp/servers/{id}/tools        the registry tools that came from this server
    POST   /mcp/servers/managed           make a new MCP server from AgentFlow's built in tools
    POST   /mcp/servers/{id}/start        start a managed server
    POST   /mcp/servers/{id}/stop         stop a managed server

For managed servers, `args` holds the names of the built in tools they offer.
"""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import McpServer, RunStep, Tool
from app.tools.builtin import BUILTIN_TOOLS
from app.db.session import get_session
from app.mcp import managed
from app.mcp.client import ServerSpec, list_tools
from app.mcp.naming import registry_tool_name, safe_input_schema
from app.schemas.mcp import (
    DiscoverOut,
    ManagedServerCreate,
    McpServerCreate,
    McpServerOut,
    McpServerUpdate,
    McpToolOut,
    _check_transport,
)

router = APIRouter(prefix="/mcp/servers", tags=["mcp servers"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Helpers ----------

def server_spec(server: McpServer) -> ServerSpec:
    return ServerSpec(
        name=server.name,
        transport=server.transport,
        command=server.command,
        args=list(server.args or []),
        env=dict(server.env or {}),
        url=server.url,
        headers=dict(server.headers or {}),
    )


def _server_out(s: McpServer) -> McpServerOut:
    return McpServerOut(
        id=s.id,
        name=s.name,
        description=s.description or "",
        transport=s.transport,
        command=s.command,
        args=list(s.args or []),
        env_keys=sorted((s.env or {}).keys()),
        url=s.url,
        header_keys=sorted((s.headers or {}).keys()),
        status=s.status,
        last_error=s.last_error,
        last_health_at=s.last_health_at,
        tool_count=s.tool_count,
        is_enabled=s.is_enabled,
        is_managed=s.is_managed,
        running=managed.is_running(s.name) if s.is_managed else None,
        created_at=s.created_at,
    )


def _tool_out(t: Tool) -> McpToolOut:
    return McpToolOut(
        id=t.id,
        name=t.name,
        mcp_tool=(t.config or {}).get("mcp_tool", ""),
        description=t.description,
        is_enabled=t.is_enabled,
    )


async def _get_server(session: AsyncSession, server_id: uuid.UUID) -> McpServer:
    server = await session.get(McpServer, server_id)
    if server is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    return server


async def _server_tools(session: AsyncSession, server_id: uuid.UUID) -> list[Tool]:
    rows = await session.scalars(select(Tool).where(Tool.mcp_server_id == server_id).order_by(Tool.name))
    return list(rows.all())


async def _check(session: AsyncSession, server: McpServer):
    """Connect to the server, save its health and return its tools (or None)."""
    try:
        discovered = await list_tools(server_spec(server))
    except ConnectionError as exc:
        server.status, server.last_error = "offline", str(exc)
        discovered = None
    else:
        server.status, server.last_error, server.tool_count = "online", None, len(discovered)
    server.last_health_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(server)
    return discovered


# ---------- Routes ----------

@router.get("", response_model=list[McpServerOut])
async def list_servers(session: SessionDep):
    rows = await session.scalars(select(McpServer).order_by(McpServer.name))
    return [_server_out(s) for s in rows.all()]


@router.post("", response_model=McpServerOut, status_code=201)
async def create_server(body: McpServerCreate, session: SessionDep):
    if await session.scalar(select(McpServer).where(McpServer.name == body.name)):
        raise HTTPException(status_code=409, detail=f"An MCP server called '{body.name}' already exists")
    server = McpServer(**body.model_dump())
    session.add(server)
    await session.commit()
    await session.refresh(server)
    await _check(session, server)  # tells you right away whether it works
    return _server_out(server)


@router.get("/{server_id}", response_model=McpServerOut)
async def get_server(server_id: uuid.UUID, session: SessionDep):
    return _server_out(await _get_server(session, server_id))


@router.patch("/{server_id}", response_model=McpServerOut)
async def update_server(server_id: uuid.UUID, body: McpServerUpdate, session: SessionDep):
    server = await _get_server(session, server_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(server, field, value)
    try:
        _check_transport(server.transport, server.command, server.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    server.status = "unknown"
    await session.commit()
    await session.refresh(server)
    return _server_out(server)


@router.delete("/{server_id}", status_code=204)
async def delete_server(server_id: uuid.UUID, session: SessionDep):
    server = await _get_server(session, server_id)
    tools = await _server_tools(session, server_id)
    if tools:
        used = await session.scalar(
            select(func.count()).select_from(RunStep).where(RunStep.tool_id.in_([t.id for t in tools]))
        )
        if used:
            raise HTTPException(
                status_code=409,
                detail=f"Its tools were used in {used} run steps. Disable the server instead",
            )
    if server.is_managed:
        await asyncio.to_thread(managed.stop, server.name)
    for tool in tools:
        await session.delete(tool)
    await session.delete(server)
    await session.commit()
    return Response(status_code=204)


@router.post("/{server_id}/check", response_model=McpServerOut)
async def check_server(server_id: uuid.UUID, session: SessionDep):
    server = await _get_server(session, server_id)
    await _check(session, server)
    return _server_out(server)


@router.post("/{server_id}/discover", response_model=DiscoverOut)
async def discover_tools(server_id: uuid.UUID, session: SessionDep):
    server = await _get_server(session, server_id)
    discovered = await _check(session, server)
    if discovered is None:
        raise HTTPException(status_code=502, detail=f"Cannot reach the MCP server: {server.last_error}")

    existing = {(t.config or {}).get("mcp_tool"): t for t in await _server_tools(session, server_id)}
    added, updated, skipped = [], [], []
    seen = set()
    for item in discovered:
        seen.add(item.name)
        description = item.description or f"{item.name} from the {server.name} MCP server"
        schema = safe_input_schema(item.input_schema)
        tool = existing.get(item.name)
        if tool is not None:
            tool.description, tool.input_schema, tool.is_enabled = description, schema, True
            updated.append(tool.name)
            continue
        name = registry_tool_name(server.name, item.name)
        if await session.scalar(select(Tool).where(func.lower(Tool.name) == name.lower())):
            skipped.append(name)
            continue
        session.add(
            Tool(
                name=name,
                description=description[:1000],
                source="mcp",
                input_schema=schema,
                config={"mcp_tool": item.name, "server_id": str(server.id)},
                timeout_seconds=30,
                mcp_server_id=server.id,
            )
        )
        added.append(name)

    disabled = []
    for mcp_name, tool in existing.items():
        if mcp_name not in seen and tool.is_enabled:
            tool.is_enabled = False  # the server no longer offers it
            disabled.append(tool.name)

    await session.commit()
    await session.refresh(server)
    return DiscoverOut(
        server=_server_out(server),
        added=added,
        updated=updated,
        disabled=disabled,
        skipped=skipped,
        tools=[_tool_out(t) for t in await _server_tools(session, server_id)],
    )


@router.get("/{server_id}/tools", response_model=list[McpToolOut])
async def server_tools(server_id: uuid.UUID, session: SessionDep):
    await _get_server(session, server_id)
    return [_tool_out(t) for t in await _server_tools(session, server_id)]


# ---------- Managed servers (made by AgentFlow) ----------

def _port_of(server: McpServer) -> int | None:
    try:
        return int((server.url or "").rsplit(":", 1)[1].split("/")[0])
    except (IndexError, ValueError):
        return None


@router.post("/managed", response_model=McpServerOut, status_code=201)
async def create_managed_server(body: ManagedServerCreate, session: SessionDep):
    if await session.scalar(select(McpServer).where(McpServer.name == body.name)):
        raise HTTPException(status_code=409, detail=f"An MCP server called '{body.name}' already exists")
    rows = await session.scalars(select(Tool).where(Tool.id.in_(body.tool_ids)))
    tools = rows.all()
    if len(tools) != len(set(body.tool_ids)):
        raise HTTPException(status_code=404, detail="Some tools were not found")
    functions = []
    for tool in tools:
        function = (tool.config or {}).get("function")
        if tool.source != "builtin" or function not in BUILTIN_TOOLS:
            raise HTTPException(
                status_code=400,
                detail=f"Only built in tools can be served for now. '{tool.name}' is a {tool.source} tool",
            )
        functions.append(function)

    others = await session.scalars(select(McpServer).where(McpServer.is_managed.is_(True)))
    taken = {p for p in (_port_of(s) for s in others.all()) if p}
    try:
        port = managed.pick_free_port(taken)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    server = McpServer(
        name=body.name,
        description=body.description or f"AgentFlow tools: {', '.join(functions)}",
        transport="streamable_http",
        url=f"http://127.0.0.1:{port}/mcp",
        args=functions,
        is_managed=True,
        status="offline",
    )
    session.add(server)
    await session.commit()
    await session.refresh(server)
    return _server_out(server)


@router.post("/{server_id}/start", response_model=McpServerOut)
async def start_managed_server(server_id: uuid.UUID, session: SessionDep):
    server = await _get_server(session, server_id)
    if not server.is_managed:
        raise HTTPException(status_code=400, detail="Only servers made by AgentFlow can be started here")
    port = _port_of(server)
    try:
        await asyncio.to_thread(managed.start, server.name, port, list(server.args or []))
    except RuntimeError as exc:
        server.status, server.last_error = "offline", str(exc)
        await session.commit()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    await _check(session, server)  # connect once to confirm it answers
    return _server_out(server)


@router.post("/{server_id}/stop", response_model=McpServerOut)
async def stop_managed_server(server_id: uuid.UUID, session: SessionDep):
    server = await _get_server(session, server_id)
    if not server.is_managed:
        raise HTTPException(status_code=400, detail="Only servers made by AgentFlow can be stopped here")
    await asyncio.to_thread(managed.stop, server.name)
    server.status, server.last_error = "offline", None
    await session.commit()
    await session.refresh(server)
    return _server_out(server)
