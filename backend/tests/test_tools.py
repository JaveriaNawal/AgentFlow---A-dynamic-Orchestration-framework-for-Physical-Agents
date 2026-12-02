"""Unit tests for the tool registry and built in tools (no database needed)."""

import pytest
from pydantic import ValidationError

from app.schemas.tools import ToolCreate
from app.tools.builtin import BUILTIN_TOOLS, calculator, get_current_time, word_count

SCHEMA = {"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]}


def test_calculator_does_basic_maths():
    assert calculator("(12 + 8) * 3")["result"] == 60
    assert calculator("2 ** 10")["result"] == 1024


def test_calculator_refuses_code():
    with pytest.raises(ValueError):
        calculator("__import__('os').system('dir')")


def test_current_time_rejects_unknown_zone():
    with pytest.raises(ValueError):
        get_current_time("Mars/Olympus")


def test_word_count():
    assert word_count("AgentFlow runs many agents") == {"words": 4, "characters": 26}


def test_builtin_tool_needs_a_known_function():
    ToolCreate(name="calc", description="Does maths", input_schema=SCHEMA, config={"function": "calculator"})
    with pytest.raises(ValidationError):
        ToolCreate(name="calc", description="Does maths", input_schema=SCHEMA, config={"function": "rm_rf"})


def test_http_tool_needs_a_url():
    with pytest.raises(ValidationError):
        ToolCreate(name="weather", description="Gets weather", source="http", input_schema=SCHEMA, config={})


def test_tool_name_must_be_simple():
    with pytest.raises(ValidationError):
        ToolCreate(name="get weather!", description="Bad name", config={"function": "calculator"})


def test_required_inputs_must_exist():
    bad = {"type": "object", "properties": {}, "required": ["city"]}
    with pytest.raises(ValidationError):
        ToolCreate(name="calc", description="Does maths", input_schema=bad, config={"function": "calculator"})


def test_every_builtin_has_a_valid_schema():
    for tool in BUILTIN_TOOLS.values():
        ToolCreate(
            name=tool.name,
            description=tool.description,
            input_schema=tool.input_schema,
            config={"function": tool.name},
        )
