"""Request and response shapes for the MCP servers API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Transport = Literal["stdio", "streamable_http"]
SERVER_NAME_PATTERN = r"^[a-z][a-z0-9_-]{1,40}$"


def _check_transport(transport: str | None, command: str | None, url: str | None) -> None:
    if transport == "stdio" and not command:
        raise ValueError("A stdio server needs a command, for example the path to python.exe")
    if transport == "streamable_http" and not (url and url.startswith(("http://", "https://"))):
        raise ValueError("A streamable_http server needs a url starting with http:// or https://")


class McpServerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=SERVER_NAME_PATTERN)
    description: str = ""
    transport: Transport
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _transport_fields(self):
        _check_transport(self.transport, self.command, self.url)
        return self


class McpServerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    url: str | None = None
    headers: dict[str, str] | None = None
    is_enabled: bool | None = None


class ManagedServerCreate(BaseModel):
    """Make a new MCP server from AgentFlow's own built in tools."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=SERVER_NAME_PATTERN)
    description: str = ""
    tool_ids: list[uuid.UUID] = Field(min_length=1)


class McpServerOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    transport: str
    command: str | None
    args: list[str]
    env_keys: list[str]  # only the names: values may be secrets
    url: str | None
    header_keys: list[str]  # only the names: values may be secrets
    status: str
    last_error: str | None
    last_health_at: datetime | None
    tool_count: int
    is_enabled: bool
    is_managed: bool
    running: bool | None  # only for managed servers: is its process running?
    created_at: datetime


class McpToolOut(BaseModel):
    id: uuid.UUID
    name: str
    mcp_tool: str
    description: str
    is_enabled: bool


class DiscoverOut(BaseModel):
    server: McpServerOut
    added: list[str]
    updated: list[str]
    disabled: list[str]
    skipped: list[str]  # name already used by another tool
    tools: list[McpToolOut]
