"""Talk to MCP servers with the official MCP Python SDK (version 2).

Every call opens a connection, does its job and closes again, so a broken
server can never keep AgentFlow busy. Calls run in their own event loop on a
separate thread. On Windows that loop is a ProactorEventLoop, which is the
loop type that can start subprocesses (needed for stdio servers).
"""

import asyncio
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

DEFAULT_TIMEOUT_S = 30.0


@dataclass
class ServerSpec:
    """Everything needed to reach one MCP server, copied from a mcp_servers row."""

    name: str
    transport: str  # stdio or streamable_http
    command: str | None = None
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class DiscoveredTool:
    name: str
    description: str
    input_schema: dict


@dataclass
class McpCallResult:
    ok: bool
    output: object = None
    error: str | None = None


# ---------- Running in a fresh event loop ----------

def _run_blocking(factory: Callable[[], Awaitable], timeout_s: float):
    async def with_timeout():
        return await asyncio.wait_for(factory(), timeout_s)

    loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
    try:
        return loop.run_until_complete(with_timeout())
    finally:
        loop.close()


async def _isolated(factory: Callable[[], Awaitable], timeout_s: float):
    return await asyncio.to_thread(_run_blocking, factory, timeout_s)


def _describe(exc: BaseException) -> str:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "The MCP server did not answer in time"
    # Errors from the SDK often arrive wrapped in an ExceptionGroup.
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        return _describe(exc.exceptions[0])
    return f"{exc.__class__.__name__}: {str(exc)[:300]}"


# ---------- Opening a client ----------

async def _with_client(spec: ServerSpec, work: Callable[[object], Awaitable]):
    from mcp import Client, StdioServerParameters

    if spec.transport == "stdio":
        params = StdioServerParameters(
            command=spec.command, args=list(spec.args or []), env=dict(spec.env or {}) or None
        )
        async with Client(params) as client:
            return await work(client)

    if spec.transport == "streamable_http":
        if not spec.headers:
            async with Client(spec.url) as client:
                return await work(client)
        # Extra headers (for example an API key) go on the HTTP client.
        import httpx2
        from mcp.client.streamable_http import streamable_http_client

        async with httpx2.AsyncClient(
            headers=spec.headers, timeout=httpx2.Timeout(30.0, read=300.0)
        ) as http_client:
            transport = streamable_http_client(spec.url, http_client=http_client)
            async with Client(transport) as client:
                return await work(client)

    raise ValueError(f"Unknown transport '{spec.transport}'")


# ---------- Public functions ----------

async def list_tools(spec: ServerSpec, timeout_s: float = DEFAULT_TIMEOUT_S) -> list[DiscoveredTool]:
    """Connect and return the server's tools. Raises with a clear message on failure."""

    async def work(client):
        result = await client.list_tools()
        return [
            DiscoveredTool(
                name=t.name,
                description=(t.description or t.title or t.name or "").strip(),
                input_schema=t.input_schema or {"type": "object", "properties": {}},
            )
            for t in result.tools
        ]

    try:
        return await _isolated(lambda: _with_client(spec, work), timeout_s)
    except BaseException as exc:  # noqa: BLE001 - report every connection problem
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        raise ConnectionError(_describe(exc)) from exc


async def call_tool(
    spec: ServerSpec, tool_name: str, arguments: dict, timeout_s: float = DEFAULT_TIMEOUT_S
) -> McpCallResult:
    """Call one tool on the server. Never raises: problems come back as ok=False."""

    async def work(client):
        result = await client.call_tool(tool_name, arguments)
        texts = [block.text for block in result.content if hasattr(block, "text")]
        output = result.structured_content if result.structured_content is not None else "\n".join(texts)
        if result.is_error:
            return McpCallResult(ok=False, error="\n".join(texts) or "The MCP tool reported an error")
        return McpCallResult(ok=True, output=output)

    try:
        return await _isolated(lambda: _with_client(spec, work), timeout_s)
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return McpCallResult(ok=False, error=_describe(exc))
