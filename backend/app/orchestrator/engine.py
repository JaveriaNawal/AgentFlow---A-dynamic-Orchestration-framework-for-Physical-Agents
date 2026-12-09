"""The orchestration engine: planner -> assigner -> executor -> aggregator.

Each step is a node in a LangGraph graph. The nodes only use the functions in
OrchestratorDeps (call the planner model, run a task, record an event), so the
whole engine can be tested with fake models and agents, without a database.

    START -> planner -> assigner -> executor -> aggregator -> END
"""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from typing import TypedDict

from app.llm.adapter import ChatResult
from app.orchestrator.assigner import AgentProfile, assign
from app.orchestrator.plan import MAX_TASKS, Plan, Task, plan_from_text, single_task_plan


@dataclass
class TaskOutcome:
    ok: bool
    answer: str | None = None
    error: str | None = None
    run_id: uuid.UUID | None = None
    latency_ms: int = 0
    prompt_tokens: int = 0  # tokens the agent used for this task
    completion_tokens: int = 0
    tool_facts: list[str] = field(default_factory=list)  # raw tool results, e.g. menu_lookup -> 650


@dataclass
class OrchestratorDeps:
    agents: list[AgentProfile]
    plan_model: Callable[[list[dict]], Awaitable[ChatResult]]  # planner and aggregator model
    run_task: Callable[[uuid.UUID, str], Awaitable[TaskOutcome]]  # run one task with one agent
    on_event: Callable[[str, dict], Awaitable[None]] | None = None  # save or stream each step
    max_tasks: int = MAX_TASKS
    # Total tokens of the whole run: planner, every agent task and the aggregator.
    usage: dict = field(default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0})


class OrchestrationState(TypedDict, total=False):
    request: str
    plan: dict
    assignments: list[dict]
    results: dict
    final_task_ids: list[str]  # saved workflows: tasks connected to the output node
    answer: str | None
    error: str | None


# ---------- Prompts ----------

PLANNER_RULES = """You are the planner of AgentFlow, a system where several AI agents work together.
Split the user's request into the fewest tasks needed, from 1 to {max_tasks}.
- Each task must be something one agent can do alone.
- Set "capability" to the best matching capability from the agent list.
- Use "depends_on" when a task needs the result of an earlier task. Tasks without dependencies run in parallel.
- Check which tools each agent has. When part of the request needs a tool, give that part to an agent that has it.
- Never let an agent do maths in its head. Put every calculation in its own task for an agent with the calculator,
  and make it depend on the tasks that find its numbers.
- Always make a separate calculation task when the request needs a total, a product, a count or any other
  calculation, even if another agent could answer the rest of the request.
- A lookup task finds facts for one unit only, such as the price of one dish and the number of people one dish serves.
  It never multiplies, adds or totals anything.
- The calculation task must list every number the user asked for. For example, "how many people do 2 dishes serve
  and what do they cost" needs both the number of people and the total price calculated.
- Write the calculation task as exact instructions, for example: "Using the price and the servings of one dish from t1,
  calculate quantity times price and quantity times servings. Give each result on its own line with a label."
- Never ask for one result to be added to another unless the user asked for a sum.
- If one agent can do the whole request with its own tools and no calculation is needed, return exactly one task.
Reply with JSON only, in this format:
{{"tasks": [{{"id": "t1", "description": "...", "capability": "...", "depends_on": []}}]}}"""

AGGREGATOR_RULES = """You combine the results of several AI agents into one final answer for the user.
Answer the user's original request directly and briefly. Use only the facts in the task results.
Some results are INTERMEDIATE: they were passed on to a later task, which used them.
Other results are FINAL. If an intermediate and a final result disagree, the FINAL result is correct,
because the later task worked from the earlier one, often with a tool such as the calculator.
Never redo or change a calculation yourself. If a task failed, say what could not be done."""


def planner_messages(request: str, agents: list[AgentProfile], max_tasks: int) -> list[dict]:
    agent_lines = "\n".join(
        f"- {a.name}: capabilities {a.capabilities or ['general']}; tools {a.tools or ['none']}. "
        f"{a.description}".strip()
        for a in agents
    )
    return [
        {"role": "system", "content": PLANNER_RULES.format(max_tasks=max_tasks)},
        {"role": "user", "content": f"Available agents:\n{agent_lines}\n\nRequest: {request}"},
    ]


def tool_fact(step_input: dict, step_output: dict, limit: int = 300) -> str:
    """One line for one tool call, e.g. demo__menu_lookup {"dish": "kheer"} -> {"price_pkr": 300}."""
    args = json.dumps(step_input.get("arguments", {}), ensure_ascii=False, default=str)
    out = json.dumps(step_output.get("output"), ensure_ascii=False, default=str)
    return f"{step_input.get('tool', 'tool')} {args} -> {out[:limit]}"


def task_prompt(request: str, task: Task, results: dict) -> str:
    lines = [f"Overall request: {request}", f"Your task: {task.description}"]
    for dep in task.depends_on:
        result = results.get(dep, {})
        lines.append(f"Result of task {dep}: {result.get('answer') or 'not available'}")
        facts = result.get("tool_facts") or []
        if facts:
            lines.append(f"Exact tool results from task {dep}:")
            lines.extend(f"- {fact}" for fact in facts)
    if any(results.get(dep, {}).get("tool_facts") for dep in task.depends_on):
        lines.append(
            "Trust the exact tool results over the wording of earlier answers. "
            "Earlier answers may already contain totals, so build your own numbers from the tool results. "
            "Work out each number the task asks for on its own and give it on its own line with a label. "
            "Never add one result to another and never multiply a result you already have by the quantity again."
        )
    lines.append("Do only your task and answer briefly.")
    return "\n".join(lines)


# ---------- Helpers ----------

async def _emit(deps: OrchestratorDeps, kind: str, data: dict) -> None:
    if deps.on_event:
        await deps.on_event(kind, data)


async def _ask_model(deps: OrchestratorDeps, messages: list[dict]) -> ChatResult:
    reply = await deps.plan_model(messages)
    deps.usage["prompt_tokens"] += reply.prompt_tokens
    deps.usage["completion_tokens"] += reply.completion_tokens
    return reply


def _plan(state: OrchestrationState) -> Plan:
    data = state["plan"]
    return Plan(
        tasks=[Task(**t) for t in data["tasks"]],
        layers=data["layers"],
        fallback_reason=data.get("fallback_reason"),
    )


# ---------- Nodes ----------

async def planner_node(state: OrchestrationState, deps: OrchestratorDeps) -> dict:
    request = state["request"]
    start = time.perf_counter()
    raw_text, tokens = "", (0, 0)
    try:
        reply = await _ask_model(deps, planner_messages(request, deps.agents, deps.max_tasks))
        raw_text, tokens = reply.text, (reply.prompt_tokens, reply.completion_tokens)
        plan = plan_from_text(reply.text, request, deps.max_tasks)
    except Exception as exc:  # the planner model failed: run the request as one task
        plan = single_task_plan(request, f"Planner model failed: {exc.__class__.__name__}: {exc}")
    await _emit(deps, "plan", {
        "plan": plan.to_dict(),
        "planner_output": raw_text,
        "prompt_tokens": tokens[0],
        "completion_tokens": tokens[1],
        "latency_ms": int((time.perf_counter() - start) * 1000),
    })
    return {"plan": plan.to_dict()}


async def assigner_node(state: OrchestrationState, deps: OrchestratorDeps) -> dict:
    assignments = [
        assign(t.id, t.capability, t.description, deps.agents).to_dict() for t in _plan(state).tasks
    ]
    await _emit(deps, "assign", {"assignments": assignments})
    return {"assignments": assignments}


async def executor_node(state: OrchestrationState, deps: OrchestratorDeps) -> dict:
    plan = _plan(state)
    tasks = {t.id: t for t in plan.tasks}
    agent_for = {a["task_id"]: a for a in state["assignments"]}
    results: dict[str, dict] = {}

    async def run_one(task_id: str) -> None:
        task, chosen = tasks[task_id], agent_for[task_id]
        failed_deps = [d for d in task.depends_on if not results.get(d, {}).get("ok")]
        if failed_deps:
            outcome = TaskOutcome(ok=False, error=f"Skipped because task {failed_deps} failed")
        else:
            await _emit(deps, "task_started", {  # live progress only, not saved as a step
                "task_id": task_id,
                "description": task.description,
                "agent_name": chosen["agent_name"],
            })
            try:
                outcome = await deps.run_task(
                    uuid.UUID(chosen["agent_id"]), task_prompt(state["request"], task, results)
                )
            except Exception as exc:  # an agent crash must not stop the other tasks
                outcome = TaskOutcome(ok=False, error=f"{exc.__class__.__name__}: {exc}")
        deps.usage["prompt_tokens"] += outcome.prompt_tokens
        deps.usage["completion_tokens"] += outcome.completion_tokens
        result = {
            "task_id": task_id,
            "description": task.description,
            "agent_name": chosen["agent_name"],
            **asdict(outcome),
            "run_id": str(outcome.run_id) if outcome.run_id else None,
        }
        results[task_id] = result
        await _emit(deps, "task", result)

    for layer in plan.layers:  # tasks in the same layer run at the same time
        await asyncio.gather(*(run_one(task_id) for task_id in layer))
    return {"results": results}


async def aggregator_node(state: OrchestrationState, deps: OrchestratorDeps) -> dict:
    results = state["results"]
    final_ids = state.get("final_task_ids")
    if final_ids:  # a saved workflow: only the tasks connected to the output node give the answer
        results = {tid: r for tid, r in results.items() if tid in final_ids}
    done = [r for r in results.values() if r["ok"]]

    # Which tasks passed their result on to a later task (intermediate) and which did not (final).
    used_by: dict[str, list[str]] = {}
    for task in state["plan"]["tasks"]:
        for dep in task.get("depends_on", []):
            used_by.setdefault(dep, []).append(task["id"])

    start = time.perf_counter()
    tokens = (0, 0)
    if not done:
        answer, error = None, "Every task failed"
    elif len(results) == 1:
        answer, error = done[0]["answer"], None
    else:
        def describe(r: dict) -> str:
            kind = (f"INTERMEDIATE, used by task {', '.join(used_by[r['task_id']])}"
                    if r["task_id"] in used_by else "FINAL")
            body = f"Result: {r['answer']}" if r["ok"] else f"Failed: {r['error']}"
            return f"Task {r['task_id']} ({r['agent_name']}, {kind}): {r['description']}\n{body}"

        summary = "\n\n".join(describe(r) for r in results.values())
        messages = [
            {"role": "system", "content": AGGREGATOR_RULES},
            {"role": "user", "content": f"Original request: {state['request']}\n\n{summary}"},
        ]
        try:
            reply = await _ask_model(deps, messages)
            answer, error, tokens = reply.text, None, (reply.prompt_tokens, reply.completion_tokens)
        except Exception:  # aggregator model failed: use the final results instead
            finals = [r for r in done if r["task_id"] not in used_by] or done
            answer, error = "\n\n".join(r["answer"] for r in finals if r["answer"]), None
    await _emit(deps, "aggregate", {
        "answer": answer,
        "error": error,
        "tasks_ok": len(done),
        "tasks_total": len(results),
        "prompt_tokens": tokens[0],
        "completion_tokens": tokens[1],
        "latency_ms": int((time.perf_counter() - start) * 1000),
    })
    return {"answer": answer, "error": error}


NODES = [
    ("planner", planner_node),
    ("assigner", assigner_node),
    ("executor", executor_node),
    ("aggregator", aggregator_node),
]


# ---------- Running the nodes ----------

def build_graph(deps: OrchestratorDeps, with_planning: bool = True):
    """The LangGraph version: each node is a step in a StateGraph.

    with_planning=False skips the planner and assigner, for saved workflows
    whose tasks and agents are already fixed on the canvas.
    """
    from langgraph.graph import END, START, StateGraph

    steps = NODES if with_planning else NODES[2:]
    graph = StateGraph(OrchestrationState)
    for name, node in steps:
        async def bound(state, _node=node):
            return await _node(state, deps)

        graph.add_node(name, bound)
    graph.add_edge(START, steps[0][0])
    for (first, _), (second, _) in zip(steps, steps[1:]):
        graph.add_edge(first, second)
    graph.add_edge(steps[-1][0], END)
    return graph.compile()


async def run_without_graph(request: str, deps: OrchestratorDeps) -> OrchestrationState:
    """The same steps in a plain loop (used in tests when LangGraph is not installed)."""
    state: OrchestrationState = {"request": request}
    for _, node in NODES:
        state.update(await node(state, deps))
    return state


async def orchestrate(request: str, deps: OrchestratorDeps) -> OrchestrationState:
    if not deps.agents:
        raise ValueError("There are no active agents to orchestrate")
    graph = build_graph(deps)
    return await graph.ainvoke({"request": request})


async def run_saved_plan(
    request: str,
    plan: dict,
    agent_for_task: dict[str, str],
    agent_names: dict[str, str],
    final_task_ids: list[str],
    deps: OrchestratorDeps,
    source: dict | None = None,
    use_graph: bool = True,
    reason: str = "chosen on the workflow canvas",
) -> OrchestrationState:
    """Run a plan whose tasks and agents are already fixed (a saved workflow or group)."""
    assignments = [
        {
            "task_id": task["id"],
            "agent_id": agent_for_task[task["id"]],
            "agent_name": agent_names.get(agent_for_task[task["id"]], "unknown agent"),
            "score": None,
            "reason": reason,
        }
        for task in plan["tasks"]
    ]
    await _emit(deps, "plan", {"plan": plan, **(source or {})})
    await _emit(deps, "assign", {"assignments": assignments})
    state: OrchestrationState = {
        "request": request,
        "plan": plan,
        "assignments": assignments,
        "final_task_ids": final_task_ids,
    }
    if use_graph:
        return await build_graph(deps, with_planning=False).ainvoke(state)
    for _, node in NODES[2:]:
        state.update(await node(state, deps))
    return state
