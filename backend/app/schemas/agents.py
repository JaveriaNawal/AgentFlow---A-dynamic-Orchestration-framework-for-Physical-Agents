"""Request and response shapes for the agent registry API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_config = ConfigDict(protected_namespaces=())
# Edit requests refuse unknown fields, so a field sent by mistake gives a clear 422 error.
_update_config = ConfigDict(protected_namespaces=(), extra="forbid")

AgentStatus = Literal["active", "paused", "draft"]


def _clean_capabilities(values: list[str] | None) -> list[str] | None:
    """Lower case, trim spaces and remove duplicates: [' Coding', 'coding'] -> ['coding']."""
    if values is None:
        return None
    cleaned: list[str] = []
    for value in values:
        tag = value.strip().lower()
        if tag and tag not in cleaned:
            cleaned.append(tag)
    return cleaned


class AgentCreate(BaseModel):
    model_config = _config

    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    system_prompt: str = ""
    model_id: uuid.UUID
    fallback_model_id: uuid.UUID | None = None
    capabilities: list[str] = Field(default_factory=list)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    status: AgentStatus = "active"

    _clean = field_validator("capabilities")(_clean_capabilities)


class AgentUpdate(BaseModel):
    model_config = _update_config

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    system_prompt: str | None = None
    model_id: uuid.UUID | None = None
    fallback_model_id: uuid.UUID | None = None  # send null to remove the fallback
    capabilities: list[str] | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    status: AgentStatus | None = None

    _clean = field_validator("capabilities")(_clean_capabilities)


class ModelSummary(BaseModel):
    model_config = _config

    id: uuid.UUID
    display_name: str
    model_name: str


class AgentOut(BaseModel):
    model_config = _config

    id: uuid.UUID
    name: str
    description: str
    system_prompt: str
    model: ModelSummary
    fallback_model: ModelSummary | None
    capabilities: list[str]
    temperature: float | None
    max_tokens: int | None
    status: str
    tool_count: int
    created_at: datetime
