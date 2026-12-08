"""Built in tools that run inside AgentFlow.

Each tool is a plain Python function plus a JSON Schema for its inputs.
The tool executor (next task) calls these functions with a timeout.
To add a tool: write the function, then add it to BUILTIN_TOOLS.
"""

import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class BuiltinTool:
    name: str
    description: str
    input_schema: dict
    function: Callable[..., dict]


# ---------- calculator ----------

_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("Exponent too large")
        return _OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_evaluate(node.operand))
    raise ValueError("Only numbers and + - * / // % ** ( ) are allowed")


def calculator(expression: str) -> dict:
    """Safely calculate an arithmetic expression such as '(12 + 8) * 3'."""
    if len(expression) > 200:
        raise ValueError("Expression is too long")
    tree = ast.parse(expression, mode="eval")
    return {"expression": expression, "result": _evaluate(tree.body)}


# ---------- current time ----------

def get_current_time(timezone: str = "Asia/Karachi") -> dict:
    """Return the current date and time in a time zone such as 'Asia/Karachi'."""
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown time zone '{timezone}'") from exc
    return {"timezone": timezone, "datetime": now.isoformat(timespec="seconds")}


# ---------- word count ----------

def word_count(text: str) -> dict:
    """Count the words and characters in a text."""
    return {"words": len(text.split()), "characters": len(text)}


# ---------- wait (for testing timeouts) ----------

def wait_seconds(seconds: float) -> dict:
    """Wait, then return. Used to test tool timeouts and failure recovery."""
    import time

    if not 0 <= seconds <= 60:
        raise ValueError("seconds must be between 0 and 60")
    time.sleep(seconds)
    return {"waited_seconds": seconds}


# ---------- catalog ----------

BUILTIN_TOOLS: dict[str, BuiltinTool] = {
    tool.name: tool
    for tool in [
        BuiltinTool(
            name="calculator",
            description="Calculate an arithmetic expression. Use it for any maths instead of guessing.",
            input_schema={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "For example (12 + 8) * 3"}
                },
                "required": ["expression"],
            },
            function=calculator,
        ),
        BuiltinTool(
            name="get_current_time",
            description="Get the current date and time in a time zone.",
            input_schema={
                "type": "object",
                "properties": {
                    "timezone": {
                        "type": "string",
                        "description": "IANA time zone, for example Asia/Karachi",
                    }
                },
                "required": [],
            },
            function=get_current_time,
        ),
        BuiltinTool(
            name="word_count",
            description="Count the words and characters in a piece of text.",
            input_schema={
                "type": "object",
                "properties": {"text": {"type": "string", "description": "The text to count"}},
                "required": ["text"],
            },
            function=word_count,
        ),
        BuiltinTool(
            name="wait_seconds",
            description="Wait for a number of seconds. Only for testing timeouts, not for agents.",
            input_schema={
                "type": "object",
                "properties": {
                    "seconds": {"type": "number", "description": "Between 0 and 60"}
                },
                "required": ["seconds"],
            },
            function=wait_seconds,
        ),
    ]
}

# Tools the seed script gives to the sample agents (wait_seconds is for tests only).
AGENT_DEFAULT_TOOLS = ["calculator", "get_current_time", "word_count"]
