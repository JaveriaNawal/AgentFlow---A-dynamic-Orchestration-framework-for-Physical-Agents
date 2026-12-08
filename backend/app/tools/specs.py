"""Turn rows of the tools table into ToolSpecs the executor can run.

MCP tools also need their MCP server, so this loads those servers in one query.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import McpServer, Tool
from app.mcp.client import ServerSpec
from app.tools.executor import ToolSpec


def _server_spec(server: McpServer) -> ServerSpec:
    return ServerSpec(
        name=server.name,
        transport=server.transport,
        command=server.command,
        args=list(server.args or []),
        env=dict(server.env or {}),
        url=server.url,
        headers=dict(server.headers or {}),
    )


async def build_tool_specs(session: AsyncSession, tools: list[Tool]) -> dict[str, ToolSpec]:
    """Return {tool name: ToolSpec}. MCP tools whose server is disabled are left out."""
    server_ids = {t.mcp_server_id for t in tools if t.source == "mcp" and t.mcp_server_id}
    servers = {}
    if server_ids:
        rows = await session.scalars(select(McpServer).where(McpServer.id.in_(server_ids)))
        servers = {s.id: s for s in rows.all()}

    specs: dict[str, ToolSpec] = {}
    for tool in tools:
        server = servers.get(tool.mcp_server_id) if tool.source == "mcp" else None
        if tool.source == "mcp" and (server is None or not server.is_enabled):
            continue
        specs[tool.name] = ToolSpec(
            name=tool.name,
            source=tool.source,
            input_schema=tool.input_schema or {},
            config=tool.config or {},
            timeout_seconds=tool.timeout_seconds,
            mcp_server=_server_spec(server) if server else None,
        )
    return specs
