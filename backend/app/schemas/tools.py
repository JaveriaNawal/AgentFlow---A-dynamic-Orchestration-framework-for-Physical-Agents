"""Request and response shapes for the tool registry API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.tools.builtin import BUILTIN_TOOLS

_config = ConfigDict(protected_namespaces=())
# Edit requests refuse unknown fields, so a field sent by mistake gives a clear 422 error.
_update_config = ConfigDict(protected_namespaces=(), extra="forbid")

# Model providers accept tool names made of letters, digits, _ and - (max 64).
TOOL_NAME_PATTERN = r"^[a-zA-Z][a-zA-Z0-9_-]{1,63}$"
ToolSource = Literal["builtin", "http"]  # "mcp" tools arrive with the MCP platform


def _check_input_schema(schema: dict | None) -> dict | None:
    """The inputs must be a JSON Schema object with a 'properties' map."""
    if schema is None:
        return None
    if schema.get("type") != "object":
        raise ValueError("input_schema must have \"type\": \"object\"")
    if not isinstance(schema.get("properties", {}), dict):
        raise ValueError("input_schema 'properties' must be an object")
    required = schema.get("required", [])
    if not isinstance(required, list) or not set(required) <= set(schema.get("properties", {})):
        raise ValueError("every name in 'required' must also be in 'properties'")
    return schema


def _check_config(source: str, config: dict) -> None:
    if source == "builtin":
        function = config.get("function")
        if function not in BUILTIN_TOOLS:
            raise ValueError(f"config.function must be one of {sorted(BUILTIN_TOOLS)}")
    elif source == "http":
        url = str(config.get("url", ""))
        if not url.startswith(("http://", "https://")):
            raise ValueError("config.url must start with http:// or https://")
        if config.get("method", "POST").upper() not in {"GET", "POST"}:
            raise ValueError("config.method must be GET or POST")


class ToolCreate(BaseModel):
    model_config = _config

    name: str = Field(pattern=TOOL_NAME_PATTERN)
    description: str = Field(min_length=5, max_length=1000)
    source: ToolSource = "builtin"
    input_schema: dict = Field(default_factory=lambda: {"type": "object", "properties": {}})
    config: dict = Field(default_factory=dict)
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    is_enabled: bool = True

    _schema = field_validator("input_schema")(lambda v: _check_input_schema(v))

    @model_validator(mode="after")
    def _source_config(self):
        _check_config(self.source, self.config)
        return self


class ToolUpdate(BaseModel):
    model_config = _update_config

    description: str | None = Field(default=None, min_length=5, max_length=1000)
    input_schema: dict | None = None
    config: dict | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=300)
    is_enabled: bool | None = None

    _schema = field_validator("input_schema")(lambda v: _check_input_schema(v))


class AgentName(BaseModel):
    id: uuid.UUID
    name: str


class ToolOut(BaseModel):
    model_config = _config

    id: uuid.UUID
    name: str
    description: str
    source: str
    input_schema: dict
    config: dict
    timeout_seconds: int
    is_enabled: bool
    agents: list[AgentName]
    created_at: datetime


class BuiltinToolOut(BaseModel):
    name: str
    description: str
    input_schema: dict


class ToolRunRequest(BaseModel):
    arguments: dict = Field(default_factory=dict)


class ToolRunOut(BaseModel):
    tool: str
    ok: bool
    output: dict | list | str | int | float | bool | None
    error: str | None
    latency_ms: int


class AgentToolsUpdate(BaseModel):
    tool_ids: list[uuid.UUID]


class AgentToolsOut(BaseModel):
    agent_id: uuid.UUID
    agent_name: str
    tools: list[ToolOut]
