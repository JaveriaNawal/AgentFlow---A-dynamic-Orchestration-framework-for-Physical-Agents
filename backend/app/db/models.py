"""Stage 2 database tables (the 8 core tables).

Design doc: "AgentFlow Database Design (Stage 2)".
Later stages add their own tables with new Alembic migrations.

After changing anything here, run from the backend folder:
    alembic revision --autogenerate -m "short message"
    alembic upgrade head
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


# ---------- Shared columns ----------

class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class CreatedMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TimestampMixin(CreatedMixin):
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ---------- 1. users ----------

class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), default="developer")  # admin, developer, viewer
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------- 2. providers ----------

class Provider(IdMixin, TimestampMixin, Base):
    __tablename__ = "providers"

    name: Mapped[str] = mapped_column(String(50), unique=True)  # openai, gemini, ollama, vllm
    kind: Mapped[str] = mapped_column(String(10))  # cloud or local
    base_url: Mapped[str] = mapped_column(String(255))
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    models: Mapped[list["LLMModel"]] = relationship(back_populates="provider")


# ---------- 3. models ----------

class LLMModel(IdMixin, TimestampMixin, Base):
    """Called LLMModel in Python so it is not confused with SQLAlchemy models."""

    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("provider_id", "model_name"),)

    provider_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("providers.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    model_name: Mapped[str] = mapped_column(String(120))  # exact name sent to the API
    context_window: Mapped[int] = mapped_column(Integer, default=8192)
    default_temperature: Mapped[float] = mapped_column(Float, default=0.2)
    default_max_tokens: Mapped[int] = mapped_column(Integer, default=1024)
    cost_input_per_1m: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    cost_output_per_1m: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    provider: Mapped[Provider] = relationship(back_populates="models")


# ---------- 6. agent_tools (link table, defined before agents and tools use it) ----------

agent_tools = Table(
    "agent_tools",
    Base.metadata,
    Column("agent_id", ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column("tool_id", ForeignKey("tools.id", ondelete="CASCADE"), primary_key=True),
)


# ---------- 4. agents ----------

class Agent(IdMixin, TimestampMixin, Base):
    __tablename__ = "agents"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    system_prompt: Mapped[str] = mapped_column(Text, default="")
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("models.id"), index=True)
    fallback_model_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("models.id"), index=True
    )
    capabilities: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)
    temperature: Mapped[float | None] = mapped_column(Float)
    max_tokens: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active, paused, draft
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    # Two links to the models table, so each relationship names its column.
    model: Mapped[LLMModel] = relationship(foreign_keys=[model_id])
    fallback_model: Mapped[LLMModel | None] = relationship(foreign_keys=[fallback_model_id])
    tools: Mapped[list["Tool"]] = relationship(secondary=agent_tools, back_populates="agents")


# ---------- 5. tools ----------

class Tool(IdMixin, TimestampMixin, Base):
    __tablename__ = "tools"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text)  # the model reads this
    source: Mapped[str] = mapped_column(String(20), default="builtin")  # builtin, http, mcp
    input_schema: Mapped[dict] = mapped_column(JSONB, default=dict)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=30)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set for tools discovered from an MCP server (source = mcp).
    mcp_server_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mcp_servers.id"), index=True)

    agents: Mapped[list[Agent]] = relationship(secondary=agent_tools, back_populates="tools")


# ---------- 7. runs ----------

class Run(IdMixin, CreatedMixin, Base):
    __tablename__ = "runs"

    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agents.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="single_agent")
    input: Mapped[str] = mapped_column(Text)
    output: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    steps: Mapped[list["RunStep"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="RunStep.step_index"
    )


# ---------- 8. run_steps ----------

class RunStep(IdMixin, CreatedMixin, Base):
    __tablename__ = "run_steps"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("runs.id", ondelete="CASCADE"), index=True
    )
    step_index: Mapped[int] = mapped_column(Integer)
    step_type: Mapped[str] = mapped_column(String(20))  # model_call, tool_call (plan, handoff later)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agents.id"), index=True)
    model_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("models.id"), index=True)
    tool_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tools.id"), index=True)
    input: Mapped[dict] = mapped_column(JSONB, default=dict)
    output: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="succeeded")
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)

    run: Mapped[Run] = relationship(back_populates="steps")


# ---------- 9. mcp_servers (MCP resource platform) ----------

class McpServer(IdMixin, TimestampMixin, Base):
    """An MCP server AgentFlow can connect to, started by command (stdio) or reached by URL."""

    __tablename__ = "mcp_servers"

    name: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    transport: Mapped[str] = mapped_column(String(20))  # stdio or streamable_http
    command: Mapped[str | None] = mapped_column(Text)  # stdio: the program to start
    args: Mapped[list] = mapped_column(JSONB, default=list)  # stdio: its arguments
    env: Mapped[dict] = mapped_column(JSONB, default=dict)  # stdio: extra environment values
    url: Mapped[str | None] = mapped_column(Text)  # streamable_http: for example http://127.0.0.1:9001/mcp
    headers: Mapped[dict] = mapped_column(JSONB, default=dict)  # streamable_http: extra headers
    status: Mapped[str] = mapped_column(String(20), default="unknown")  # unknown, online, offline
    last_error: Mapped[str | None] = mapped_column(Text)
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tool_count: Mapped[int] = mapped_column(Integer, default=0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # True for servers that AgentFlow creates and runs itself (next task).
    is_managed: Mapped[bool] = mapped_column(Boolean, default=False)


# ---------- 10. workflows (saved workflows from the Workflow canvas) ----------

class Workflow(IdMixin, TimestampMixin, Base):
    """A fixed workflow drawn on the canvas: which agent does what, and in which order.

    graph holds the React Flow nodes and edges. See docs/workflow-format.md.
    """

    __tablename__ = "workflows"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    graph: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


# ---------- 11. agent groups (teams of agents) ----------

class AgentGroup(IdMixin, TimestampMixin, Base):
    """A team of agents that works on one request together.

    coordination:
    - sequential: members work in order, each gets the previous member's result
    - parallel: members work at the same time, their answers are combined
    - hierarchical: the lead agent splits the request among the members and combines the results
    """

    __tablename__ = "agent_groups"

    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    coordination: Mapped[str] = mapped_column(String(20), default="sequential")
    lead_agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agents.id"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)

    members: Mapped[list["AgentGroupMember"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="AgentGroupMember.position"
    )


class AgentGroupMember(Base):
    __tablename__ = "agent_group_members"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_groups.id", ondelete="CASCADE"), primary_key=True
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)  # order for sequential groups
    role: Mapped[str] = mapped_column(Text, default="")  # what this member does in the group

    group: Mapped[AgentGroup] = relationship(back_populates="members")
