"""Unit tests for the agent registry that need no running database."""

import uuid

import pytest
from pydantic import ValidationError

from app.schemas.agents import AgentCreate, AgentUpdate

MODEL_ID = uuid.uuid4()


def test_capabilities_are_cleaned():
    agent = AgentCreate(name="Coder", model_id=MODEL_ID, capabilities=[" Coding", "coding", "REVIEW", ""])
    assert agent.capabilities == ["coding", "review"]


def test_status_must_be_known():
    with pytest.raises(ValidationError):
        AgentCreate(name="Coder", model_id=MODEL_ID, status="sleeping")


def test_name_is_required_and_not_too_short():
    with pytest.raises(ValidationError):
        AgentCreate(name="A", model_id=MODEL_ID)


def test_update_only_contains_sent_fields():
    update = AgentUpdate(status="paused")
    assert update.model_dump(exclude_unset=True) == {"status": "paused"}


def test_update_refuses_unknown_fields():
    with pytest.raises(ValidationError):
        AgentUpdate(message="What time is it?")
