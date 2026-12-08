"""Tests for the MCP platform pieces that need no running MCP server."""

import pytest
from pydantic import ValidationError

from app.mcp.naming import registry_tool_name, safe_input_schema
from app.schemas.mcp import McpServerCreate


def test_tool_names_carry_the_server_name():
    assert registry_tool_name("demo", "add_numbers") == "demo__add_numbers"
    assert registry_tool_name("my server", "search.web") == "my_server__search_web"


def test_tool_names_are_never_too_long():
    assert len(registry_tool_name("s" * 40, "t" * 80)) == 64


def test_bad_schemas_become_an_empty_object_schema():
    assert safe_input_schema(None) == {"type": "object", "properties": {}}
    assert safe_input_schema({"type": "string"}) == {"type": "object", "properties": {}}


def test_required_inputs_must_exist_in_properties():
    schema = safe_input_schema({"type": "object", "properties": {"a": {}}, "required": ["a", "b"]})
    assert schema["required"] == ["a"]


def test_stdio_server_needs_a_command():
    with pytest.raises(ValidationError):
        McpServerCreate(name="demo", transport="stdio")


def test_http_server_needs_a_url():
    with pytest.raises(ValidationError):
        McpServerCreate(name="demo", transport="streamable_http", url="localhost:9001")


def test_valid_servers_are_accepted():
    McpServerCreate(name="demo", transport="stdio", command="python", args=["demo_server.py"])
    McpServerCreate(name="web-demo", transport="streamable_http", url="http://127.0.0.1:9001/mcp")


def test_managed_server_needs_at_least_one_tool():
    from app.schemas.mcp import ManagedServerCreate

    with pytest.raises(ValidationError):
        ManagedServerCreate(name="agentflow-tools", tool_ids=[])


def test_free_port_skips_taken_ports():
    from app.mcp import managed

    first = managed.pick_free_port(set())
    assert first in managed.PORT_RANGE
    assert managed.pick_free_port({first}) != first


def test_port_is_read_from_the_server_url():
    from app.api.mcp import _port_of
    from app.db.models import McpServer

    assert _port_of(McpServer(url="http://127.0.0.1:9105/mcp")) == 9105
    assert _port_of(McpServer(url=None)) is None


def test_stopping_an_unknown_server_is_safe():
    from app.mcp import managed

    assert managed.stop("never-started-server") is False
