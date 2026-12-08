"""The saved workflow format, and how a workflow becomes a plan the executor can run.

A workflow is the React Flow graph from the Workflow canvas (see docs/workflow-format.md):

    {"nodes": [
        {"id": "in",  "type": "input",  "position": {"x": 0, "y": 0}, "data": {"label": "Request"}},
        {"id": "a1",  "type": "agent",  "position": {"x": 250, "y": 0},
         "data": {"agent_id": "<uuid>", "instruction": "Find the prices"}},
        {"id": "out", "type": "output", "position": {"x": 500, "y": 0}, "data": {"label": "Answer"}}
     ],
     "edges": [{"id": "e1", "source": "in", "target": "a1"},
               {"id": "e2", "source": "a1", "target": "out"}]}

Rules:
- exactly one input node and one output node
- every agent node has a valid agent_id and is reached from the input node
- an edge from agent A to agent B means B waits for A and receives A's result
- agent nodes connected to the output node give the final answer
- no cycles, at most 12 agent nodes
React Flow adds extra fields (width, selected, style ...). They are kept and ignored.
"""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.orchestrator.plan import Plan, PlanError, Task, order_tasks

MAX_AGENT_NODES = 12


class Position(BaseModel):
    model_config = ConfigDict(extra="allow")
    x: float = 0
    y: float = 0


class WorkflowNode(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    type: Literal["input", "agent", "output"]
    position: Position = Field(default_factory=Position)
    data: dict = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    source: str
    target: str


class WorkflowGraph(BaseModel):
    model_config = ConfigDict(extra="allow")

    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)


class WorkflowError(ValueError):
    """The workflow cannot run. The message says what to fix on the canvas."""


class CompiledWorkflow(BaseModel):
    """A workflow turned into what the executor needs."""

    plan: dict  # Plan.to_dict()
    agent_for_task: dict[str, str]  # task (node) id -> agent id
    final_task_ids: list[str]  # agent nodes connected to the output node


def compile_workflow(graph: WorkflowGraph) -> CompiledWorkflow:
    """Check a workflow and turn it into a plan. Raises WorkflowError with a clear reason."""
    nodes = {}
    for node in graph.nodes:
        if node.id in nodes:
            raise WorkflowError(f"Two nodes have the id '{node.id}'")
        nodes[node.id] = node

    inputs = [n for n in graph.nodes if n.type == "input"]
    outputs = [n for n in graph.nodes if n.type == "output"]
    agents = [n for n in graph.nodes if n.type == "agent"]
    if len(inputs) != 1 or len(outputs) != 1:
        raise WorkflowError("A workflow needs exactly one input node and one output node")
    if not agents:
        raise WorkflowError("Add at least one agent node")
    if len(agents) > MAX_AGENT_NODES:
        raise WorkflowError(f"A workflow can have at most {MAX_AGENT_NODES} agent nodes")
    start, end = inputs[0].id, outputs[0].id

    incoming: dict[str, list[str]] = {n.id: [] for n in graph.nodes}
    outgoing: dict[str, list[str]] = {n.id: [] for n in graph.nodes}
    for edge in graph.edges:
        if edge.source not in nodes or edge.target not in nodes:
            raise WorkflowError(f"An edge connects to a node that does not exist ({edge.source} -> {edge.target})")
        if edge.target == start:
            raise WorkflowError("Nothing can connect into the input node")
        if edge.source == end:
            raise WorkflowError("Nothing can leave the output node")
        if edge.source == start and edge.target == end:
            raise WorkflowError("The input node cannot connect straight to the output node")
        incoming[edge.target].append(edge.source)
        outgoing[edge.source].append(edge.target)

    agent_for_task: dict[str, str] = {}
    tasks = []
    for node in agents:
        label = node.data.get("label") or node.id
        try:
            agent_for_task[node.id] = str(uuid.UUID(str(node.data.get("agent_id"))))
        except ValueError as exc:
            raise WorkflowError(f"Agent node '{label}' has no agent chosen") from exc
        if not incoming[node.id]:
            raise WorkflowError(f"Agent node '{label}' has nothing connected into it")
        instruction = str(node.data.get("instruction") or "").strip()
        tasks.append(
            Task(
                id=node.id,
                description=instruction or "Answer the request",
                capability="workflow",
                depends_on=[s for s in incoming[node.id] if s != start],
            )
        )

    # Every agent must be reachable from the input node.
    reached, todo = set(), [start]
    while todo:
        for target in outgoing[todo.pop()]:
            if target not in reached:
                reached.add(target)
                todo.append(target)
    unreached = [n.data.get("label") or n.id for n in agents if n.id not in reached]
    if unreached:
        raise WorkflowError(f"These agent nodes are not connected to the input: {unreached}")

    final_task_ids = [s for s in incoming[end] if s in agent_for_task]
    if not final_task_ids:
        raise WorkflowError("Connect at least one agent node to the output node")

    try:
        layers = order_tasks(tasks, MAX_AGENT_NODES)
    except PlanError as exc:
        raise WorkflowError(str(exc).replace("plan", "workflow").replace("task", "node")) from exc

    return CompiledWorkflow(
        plan=Plan(tasks=tasks, layers=layers).to_dict(),
        agent_for_task=agent_for_task,
        final_task_ids=final_task_ids,
    )
