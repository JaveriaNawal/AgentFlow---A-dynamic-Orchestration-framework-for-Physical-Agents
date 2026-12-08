"""Request and response shapes for chatting with agents and reading saved runs."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_config = ConfigDict(protected_namespaces=())


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=20)


class RunStepOut(BaseModel):
    model_config = _config

    step_index: int
    step_type: str
    status: str
    model_id: uuid.UUID | None
    tool_id: uuid.UUID | None
    input: dict
    output: dict
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int
    error: str | None


class RunSummary(BaseModel):
    model_config = _config

    id: uuid.UUID
    agent_id: uuid.UUID | None
    agent_name: str | None
    mode: str
    input: str
    output: str | None
    status: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class RunOut(RunSummary):
    steps: list[RunStepOut]
