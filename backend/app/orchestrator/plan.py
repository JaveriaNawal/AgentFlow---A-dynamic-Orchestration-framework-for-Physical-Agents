"""Plans: the list of tasks the orchestrator runs for one request.

A plan comes from the planner model as JSON:
    {"tasks": [
        {"id": "t1", "description": "...", "capability": "coding", "depends_on": []},
        {"id": "t2", "description": "...", "capability": "review", "depends_on": ["t1"]}
    ]}

This file reads that JSON safely and checks it: no empty plan, no more than
the task limit, unique ids, dependencies that exist and no cycles. A plan that
fails any check is replaced by a one task plan, so a request always runs.
"""

import json
import re
from dataclasses import asdict, dataclass, field

MAX_TASKS = 8


@dataclass
class Task:
    id: str
    description: str
    capability: str = "general"
    depends_on: list[str] = field(default_factory=list)


@dataclass
class Plan:
    tasks: list[Task]
    layers: list[list[str]] = field(default_factory=list)  # tasks that can run together, in order
    fallback_reason: str | None = None  # set when the planner's plan was replaced

    def to_dict(self) -> dict:
        return asdict(self)


class PlanError(ValueError):
    """The planner's answer is not a usable plan."""


def _extract_json(text: str) -> dict:
    """Models often wrap JSON in ``` fences or add a sentence. Find the JSON object."""
    cleaned = re.sub(r"```(?:json)?", "", text or "").strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        raise PlanError("No JSON object in the planner's answer")
    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise PlanError(f"The planner's JSON is not valid: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise PlanError("The planner's JSON is not an object")
    return data


def parse_plan(text: str) -> list[Task]:
    data = _extract_json(text)
    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise PlanError("The plan has no tasks")
    tasks = []
    for index, raw in enumerate(raw_tasks, start=1):
        if not isinstance(raw, dict) or not str(raw.get("description", "")).strip():
            raise PlanError(f"Task {index} has no description")
        depends = raw.get("depends_on") or []
        if not isinstance(depends, list):
            raise PlanError(f"Task {index} depends_on must be a list")
        tasks.append(
            Task(
                id=str(raw.get("id") or f"t{index}").strip(),
                description=str(raw["description"]).strip(),
                capability=str(raw.get("capability") or "general").strip().lower(),
                depends_on=[str(d).strip() for d in depends],
            )
        )
    return tasks


def order_tasks(tasks: list[Task], max_tasks: int = MAX_TASKS) -> list[list[str]]:
    """Check the tasks and return them in layers. Raises PlanError on any problem."""
    if len(tasks) > max_tasks:
        raise PlanError(f"The plan has {len(tasks)} tasks, the limit is {max_tasks}")
    ids = [t.id for t in tasks]
    if len(set(ids)) != len(ids):
        raise PlanError("Two tasks have the same id")
    known = set(ids)
    for task in tasks:
        if task.id in task.depends_on:
            raise PlanError(f"Task {task.id} depends on itself")
        missing = [d for d in task.depends_on if d not in known]
        if missing:
            raise PlanError(f"Task {task.id} depends on unknown tasks {missing}")

    # Kahn's method: repeatedly take every task whose dependencies are done.
    waiting = {t.id: set(t.depends_on) for t in tasks}
    done: set[str] = set()
    layers: list[list[str]] = []
    while waiting:
        ready = sorted(tid for tid, deps in waiting.items() if deps <= done)
        if not ready:
            raise PlanError(f"The plan has a cycle between tasks {sorted(waiting)}")
        layers.append(ready)
        done.update(ready)
        for tid in ready:
            del waiting[tid]
    return layers


def single_task_plan(request: str, reason: str) -> Plan:
    task = Task(id="t1", description=request, capability="general")
    return Plan(tasks=[task], layers=[["t1"]], fallback_reason=reason)


def plan_from_text(text: str, request: str, max_tasks: int = MAX_TASKS) -> Plan:
    """Read and check the planner's answer. Never raises: falls back to one task."""
    try:
        tasks = parse_plan(text)
        layers = order_tasks(tasks, max_tasks)
    except PlanError as exc:
        return single_task_plan(request, str(exc))
    return Plan(tasks=tasks, layers=layers)
