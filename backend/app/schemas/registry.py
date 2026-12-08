"""Request and response shapes for the model registry API."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Field names such as model_name start with "model_", which Pydantic reserves
# by default. protected_namespaces=() allows them.
_config = ConfigDict(protected_namespaces=())
# Edit requests refuse unknown fields, so a field sent by mistake gives a clear 422 error.
_update_config = ConfigDict(protected_namespaces=(), extra="forbid")


# ---------- Providers ----------

class ProviderCreate(BaseModel):
    model_config = _config

    name: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_-]+$")
    kind: Literal["cloud", "local"]
    base_url: str = Field(pattern=r"^https?://")
    api_key: str | None = None
    is_enabled: bool = True


class ProviderUpdate(BaseModel):
    model_config = _update_config

    kind: Literal["cloud", "local"] | None = None
    base_url: str | None = Field(default=None, pattern=r"^https?://")
    api_key: str | None = None  # send "" to remove the saved key
    is_enabled: bool | None = None


class ProviderOut(BaseModel):
    model_config = _config

    id: uuid.UUID
    name: str
    kind: str
    base_url: str
    is_enabled: bool
    has_api_key: bool
    api_key_masked: str | None
    created_at: datetime


# ---------- Models ----------

class ModelCreate(BaseModel):
    model_config = _config

    provider_id: uuid.UUID
    display_name: str = Field(min_length=1, max_length=120)
    model_name: str = Field(min_length=1, max_length=120)
    context_window: int = Field(default=8192, gt=0)
    default_temperature: float = Field(default=0.2, ge=0, le=2)
    default_max_tokens: int = Field(default=1024, gt=0)
    cost_input_per_1m: Decimal | None = Field(default=None, ge=0)
    cost_output_per_1m: Decimal | None = Field(default=None, ge=0)
    is_enabled: bool = True


class ModelUpdate(BaseModel):
    model_config = _update_config

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    model_name: str | None = Field(default=None, min_length=1, max_length=120)
    context_window: int | None = Field(default=None, gt=0)
    default_temperature: float | None = Field(default=None, ge=0, le=2)
    default_max_tokens: int | None = Field(default=None, gt=0)
    cost_input_per_1m: Decimal | None = Field(default=None, ge=0)
    cost_output_per_1m: Decimal | None = Field(default=None, ge=0)
    is_enabled: bool | None = None


class ModelOut(BaseModel):
    model_config = _config

    id: uuid.UUID
    provider_id: uuid.UUID
    provider_name: str
    display_name: str
    model_name: str
    context_window: int
    default_temperature: float
    default_max_tokens: int
    cost_input_per_1m: Decimal | None
    cost_output_per_1m: Decimal | None
    is_enabled: bool
    created_at: datetime


class ModelTestRequest(BaseModel):
    prompt: str = "Reply with one short sentence: who are you?"
