"""Tests for the tool executor. Built in tools really run in a separate process."""

import asyncio

from app.tools.executor import ToolSpec, check_arguments, execute_tool

CALC = ToolSpec(
    name="calculator",
    source="builtin",
    input_schema={
        "type": "object",
        "properties": {"expression": {"type": "string"}},
        "required": ["expression"],
    },
    config={"function": "calculator"},
    timeout_seconds=10,
)


def run(spec, arguments):
    return asyncio.run(execute_tool(spec, arguments))


def test_builtin_tool_runs_in_its_own_process():
    result = run(CALC, {"expression": "(12 + 8) * 3"})
    assert result.ok, result.error
    assert result.output["result"] == 60
    assert result.latency_ms >= 0


def test_missing_input_is_reported_not_raised():
    result = run(CALC, {})
    assert not result.ok
    assert "missing required input 'expression'" in result.error


def test_wrong_type_and_unknown_input_are_reported():
    problems = check_arguments(CALC.input_schema, {"expression": 5, "extra": 1})
    assert "input 'expression' must be a string" in problems
    assert "unknown input 'extra'" in problems


def test_error_inside_tool_is_returned_as_text():
    result = run(CALC, {"expression": "1 / 0"})
    assert not result.ok
    assert "ZeroDivisionError" in result.error


def test_slow_tool_is_stopped_at_the_timeout():
    slow = ToolSpec(
        name="wait_seconds",
        source="builtin",
        input_schema={
            "type": "object",
            "properties": {"seconds": {"type": "number"}},
            "required": ["seconds"],
        },
        config={"function": "wait_seconds"},
        timeout_seconds=1,
    )
    result = run(slow, {"seconds": 5})
    assert not result.ok
    assert "did not finish within 1 seconds" in result.error
    assert result.latency_ms < 4000  # stopped long before the 5 seconds


def test_unknown_source_is_refused():
    result = run(ToolSpec(name="x", source="ftp"), {})
    assert not result.ok
    assert "cannot run yet" in result.error


def test_mcp_tool_without_server_is_refused():
    result = run(ToolSpec(name="demo__add", source="mcp"), {})
    assert not result.ok
    assert "no server attached" in result.error


def test_mcp_tool_is_called_on_its_server(monkeypatch):
    from app.mcp import client

    calls = []

    async def fake_call_tool(server, tool_name, arguments, timeout_s=30):
        calls.append((server.name, tool_name, arguments))
        return client.McpCallResult(ok=True, output={"found": True, "price_pkr": 1800})

    monkeypatch.setattr(client, "call_tool", fake_call_tool)
    server = client.ServerSpec(name="demo", transport="stdio", command="python")
    spec = ToolSpec(
        name="demo__menu_lookup",
        source="mcp",
        input_schema={"type": "object", "properties": {"dish": {"type": "string"}}, "required": ["dish"]},
        config={"mcp_tool": "menu_lookup"},
        mcp_server=server,
    )
    result = run(spec, {"dish": "chicken karahi"})
    assert result.ok and result.output["price_pkr"] == 1800
    assert calls == [("demo", "menu_lookup", {"dish": "chicken karahi"})]
