"""Checks the table definitions without needing a running database."""

from app.db import models  # noqa: F401  (import registers the tables)
from app.db.session import Base

CORE_TABLES = {
    "users",
    "providers",
    "models",
    "agents",
    "tools",
    "agent_tools",
    "runs",
    "run_steps",
}


def test_all_core_tables_exist():
    assert CORE_TABLES <= set(Base.metadata.tables)


def test_run_steps_are_deleted_with_their_run():
    fk = next(iter(Base.metadata.tables["run_steps"].c.run_id.foreign_keys))
    assert fk.ondelete == "CASCADE"


def test_agent_has_main_and_fallback_model():
    cols = Base.metadata.tables["agents"].c
    assert not cols.model_id.nullable
    assert cols.fallback_model_id.nullable
