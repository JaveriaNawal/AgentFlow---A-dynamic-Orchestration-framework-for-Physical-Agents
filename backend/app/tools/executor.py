"""Tool executor: runs a saved tool safely and always returns a ToolResult.

- builtin tools run in a separate Python process. If the tool takes longer than
  its timeout, the process is stopped, so a stuck tool can never freeze AgentFlow.
- http tools call their URL with the same timeout.
- mcp tools are called on their MCP server with the same timeout.
- Inputs are checked against the tool's input schema before anything runs.

The executor never raises for tool problems. It returns ok=False with an error
message, so the agent runner can tell the model what went wrong.
"""

import asyncio
import json
import multiprocessing
import time
from dataclasses import asdict, dataclass, field

MAX_OUTPUT_CHARS = 8000

# "spawn" starts a fresh Python process on every system, the same way Windows does.
_ctx = multiprocessing.get_context("spawn")


@dataclass
class ToolSpec:
    """Everything the executor needs, copied from a row of the tools table."""

    name: str
    source: str  # builtin, http or mcp
    input_schema: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)
    timeout_seconds: int = 30
    mcp_server: object | None = None  # a ServerSpec, only for mcp tools


@dataclass
class ToolResult:
    tool: str
    ok: bool
    output: dict | list | str | int | float | bool | None = None
    error: str | None = None
    latency_ms: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


# ---------- Input checks ----------

_JSON_TYPES = {
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "object": dict,
    "array": list,
}


def check_arguments(schema: dict, arguments: dict) -> list[str]:
    """Return a list of problems. An empty list means the arguments are fine."""
    if not isinstance(arguments, dict):
        return ["arguments must be a JSON object"]
    problems: list[str] = []
    properties = schema.get("properties", {}) or {}

    for name in schema.get("required", []) or []:
        if name not in arguments:
            problems.append(f"missing required input '{name}'")

    for name, value in arguments.items():
        if properties and name not in properties:
            problems.append(f"unknown input '{name}'")
            continue
        expected = (properties.get(name) or {}).get("type")
        python_type = _JSON_TYPES.get(expected)
        if python_type is None:
            continue
        # In Python, True is also an int, so check booleans separately.
        is_bool = isinstance(value, bool)
        if expected in ("number", "integer") and is_bool:
            problems.append(f"input '{name}' must be a {expected}")
        elif not isinstance(value, python_type):
            problems.append(f"input '{name}' must be a {expected}")
    return problems


def _limit(output):
    """Keep outputs JSON friendly and not too long for the model."""
    text = json.dumps(output, default=str)
    if len(text) <= MAX_OUTPUT_CHARS:
        return json.loads(text)
    return text[:MAX_OUTPUT_CHARS] + " ...[cut]"


# ---------- builtin tools (separate process) ----------

def _builtin_worker(conn, function_name: str, arguments: dict) -> None:
    """Runs inside the child process."""
    try:
        from app.tools.builtin import BUILTIN_TOOLS

        result = BUILTIN_TOOLS[function_name].function(**arguments)
        conn.send(("ok", result))
    except Exception as exc:  # report every error back to the parent
        conn.send(("error", f"{exc.__class__.__name__}: {exc}"))
    finally:
        conn.close()


def _run_builtin_blocking(function_name: str, arguments: dict, timeout_s: float) -> tuple[str, object]:
    receiver, sender = _ctx.Pipe(duplex=False)
    process = _ctx.Process(
        target=_builtin_worker, args=(sender, function_name, arguments), daemon=True
    )
    process.start()
    sender.close()
    try:
        if receiver.poll(timeout_s):
            status, payload = receiver.recv()
            process.join(2)
            return status, payload
        return "timeout", f"Tool did not finish within {timeout_s:g} seconds"
    except EOFError:
        return "error", "Tool process stopped without a result"
    finally:
        if process.is_alive():
            process.terminate()
            process.join(2)
        receiver.close()


async def _run_builtin(spec: ToolSpec, arguments: dict) -> tuple[str, object]:
    from app.tools.builtin import BUILTIN_TOOLS

    function_name = spec.config.get("function", spec.name)
    if function_name not in BUILTIN_TOOLS:
        return "error", f"Unknown built in function '{function_name}'"
    # The waiting happens in a thread, so the API stays responsive.
    return await asyncio.to_thread(
        _run_builtin_blocking, function_name, arguments, spec.timeout_seconds
    )


# ---------- http tools ----------

async def _run_http(spec: ToolSpec, arguments: dict) -> tuple[str, object]:
    import httpx

    url = spec.config.get("url", "")
    method = str(spec.config.get("method", "POST")).upper()
    headers = spec.config.get("headers", {}) or {}
    try:
        async with httpx.AsyncClient(timeout=spec.timeout_seconds) as client:
            if method == "GET":
                response = await client.get(url, params=arguments, headers=headers)
            else:
                response = await client.post(url, json=arguments, headers=headers)
    except httpx.TimeoutException:
        return "timeout", f"Tool did not finish within {spec.timeout_seconds} seconds"
    except httpx.RequestError as exc:
        return "error", f"Cannot reach {url}: {exc.__class__.__name__}"

    try:
        body = response.json()
    except ValueError:
        body = response.text
    if response.status_code >= 400:
        return "error", f"HTTP {response.status_code}: {str(body)[:300]}"
    return "ok", body


# ---------- mcp tools ----------

async def _run_mcp(spec: ToolSpec, arguments: dict) -> tuple[str, object]:
    from app.mcp.client import call_tool

    if spec.mcp_server is None:
        return "error", "This MCP tool has no server attached"
    tool_name = spec.config.get("mcp_tool", spec.name)
    result = await call_tool(spec.mcp_server, tool_name, arguments, timeout_s=spec.timeout_seconds)
    if result.ok:
        return "ok", result.output
    return "error", result.error


# ---------- Public entry point ----------

async def execute_tool(spec: ToolSpec, arguments: dict | None) -> ToolResult:
    """Check the inputs, run the tool and return a ToolResult. Never raises."""
    arguments = arguments or {}
    start = time.perf_counter()

    def finish(ok: bool, output=None, error: str | None = None) -> ToolResult:
        return ToolResult(
            tool=spec.name,
            ok=ok,
            output=_limit(output) if ok else None,
            error=error,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    problems = check_arguments(spec.input_schema or {}, arguments)
    if problems:
        return finish(False, error="Invalid inputs: " + "; ".join(problems))

    if spec.source == "builtin":
        status, payload = await _run_builtin(spec, arguments)
    elif spec.source == "http":
        status, payload = await _run_http(spec, arguments)
    elif spec.source == "mcp":
        status, payload = await _run_mcp(spec, arguments)
    else:
        return finish(False, error=f"Tools from source '{spec.source}' cannot run yet")

    if status == "ok":
        return finish(True, output=payload)
    return finish(False, error=str(payload))
