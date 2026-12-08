"""Names for tools discovered from MCP servers.

Two servers may both have a tool called "search", so every MCP tool is saved
as "<server>__<tool>", for example "github__search". Names keep to the
characters models accept: letters, digits, _ and -, at most 64.
"""

import re

MAX_TOOL_NAME = 64
_NOT_ALLOWED = re.compile(r"[^a-zA-Z0-9_-]+")


def clean(text: str) -> str:
    return _NOT_ALLOWED.sub("_", text).strip("_") or "tool"


def registry_tool_name(server_name: str, mcp_tool_name: str) -> str:
    name = f"{clean(server_name)}__{clean(mcp_tool_name)}"
    if not name[0].isalpha():
        name = "t" + name
    return name[:MAX_TOOL_NAME]


def safe_input_schema(schema: dict | None) -> dict:
    """MCP servers send a JSON Schema. Make sure it is an object schema."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        return {"type": "object", "properties": {}}
    clean_schema = dict(schema)
    clean_schema.setdefault("properties", {})
    required = clean_schema.get("required") or []
    clean_schema["required"] = [r for r in required if r in clean_schema["properties"]]
    return clean_schema
