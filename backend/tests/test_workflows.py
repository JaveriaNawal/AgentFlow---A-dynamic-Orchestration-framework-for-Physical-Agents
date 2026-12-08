"""Tests for the saved workflow format and for running a saved workflow (no database)."""

import asyncio
import uuid

import pytest

from app.llm.adapter import ChatResult
from app.orchestrator.engine import OrchestratorDeps, TaskOutcome, run_saved_plan
from app.workflows.format import WorkflowError, WorkflowGraph, compile_workflow

WAITER, HELPER, REVIEWER = (str(uuid.uuid4()) for _ in range(3))
NAMES = {WAITER: "Waiter", HELPER: "General Assistant", REVIEWER: "Code Reviewer"}


def graph(nodes, edges):
    return WorkflowGraph.model_validate({
        "nodes": [{"id": i, "type": t, "position": {"x": 0, "y": 0}, "data": d, "selected": False}
                  for i, t, d in nodes],
        "edges": [{"id": f"e{n}", "source": s, "target": t} for n, (s, t) in enumerate(edges)],
    })


def menu_total_review():
    """input -> prices -> total -> output, and input -> review -> output."""
    return graph(
        [("in", "input", {"label": "Request"}),
         ("prices", "agent", {"agent_id": WAITER, "instruction": "Find the prices"}),
         ("total", "agent", {"agent_id": HELPER, "instruction": "Calculate the total"}),
         ("review", "agent", {"agent_id": REVIEWER, "instruction": "Review the code"}),
         ("out", "output", {"label": "Answer"})],
        [("in", "prices"), ("prices", "total"), ("total", "out"), ("in", "review"), ("review", "out")],
    )


def test_valid_workflow_becomes_a_plan():
    compiled = compile_workflow(menu_total_review())
    assert compiled.plan["layers"] == [["prices", "review"], ["total"]]
    assert compiled.agent_for_task["total"] == HELPER
    assert sorted(compiled.final_task_ids) == ["review", "total"]
    total = next(t for t in compiled.plan["tasks"] if t["id"] == "total")
    assert total["depends_on"] == ["prices"]  # the edge from the input node is not a dependency


def test_react_flow_extra_fields_are_kept():
    g = menu_total_review()
    assert g.model_dump()["nodes"][0]["selected"] is False


@pytest.mark.parametrize("nodes,edges,problem", [
    ([("a", "agent", {"agent_id": WAITER}), ("out", "output", {})], [("a", "out")], "exactly one input"),
    ([("in", "input", {}), ("out", "output", {})], [], "at least one agent"),
    ([("in", "input", {}), ("a", "agent", {}), ("out", "output", {})],
     [("in", "a"), ("a", "out")], "no agent chosen"),
    ([("in", "input", {}), ("a", "agent", {"agent_id": WAITER}), ("b", "agent", {"agent_id": HELPER}),
      ("out", "output", {})], [("in", "a"), ("a", "out"), ("b", "out")], "nothing connected into it"),
    ([("in", "input", {}), ("a", "agent", {"agent_id": WAITER}), ("out", "output", {})],
     [("in", "a")], "Connect at least one agent node to the output"),
    ([("in", "input", {}), ("a", "agent", {"agent_id": WAITER}), ("b", "agent", {"agent_id": HELPER}),
      ("out", "output", {})], [("in", "a"), ("a", "b"), ("b", "a"), ("b", "out")], "cycle"),
    ([("in", "input", {}), ("a", "agent", {"agent_id": WAITER}), ("out", "output", {})],
     [("in", "a"), ("a", "out"), ("in", "out")], "straight to the output"),
])
def test_broken_workflows_explain_the_problem(nodes, edges, problem):
    with pytest.raises(WorkflowError, match=problem):
        compile_workflow(graph(nodes, edges))


def fake_deps():
    seen = []

    async def plan_model(messages):
        return ChatResult("fake", "m", "Combined answer", 30, 10, 5)

    async def run_task(agent_id, prompt):
        seen.append((NAMES[str(agent_id)], prompt))
        return TaskOutcome(ok=True, answer=f"{NAMES[str(agent_id)]} done", run_id=uuid.uuid4())

    events = []

    async def on_event(kind, data):
        events.append(kind)

    return OrchestratorDeps(agents=[], plan_model=plan_model, run_task=run_task, on_event=on_event), seen, events


def run_compiled(use_graph):
    compiled = compile_workflow(menu_total_review())
    deps, seen, events = fake_deps()
    state = asyncio.run(run_saved_plan(
        "Prices, total and review", compiled.plan, compiled.agent_for_task, NAMES,
        compiled.final_task_ids, deps, source={"workflow_name": "Menu demo"}, use_graph=use_graph,
    ))
    return state, seen, events


def test_saved_workflow_runs_its_fixed_agents_in_order():
    state, seen, events = run_compiled(use_graph=False)
    assert state["answer"] == "Combined answer"
    assert [k for k in events if k != "task_started"] == ["plan", "assign", "task", "task", "task", "aggregate"]
    assert [name for name, _ in seen][-1] == "General Assistant"  # total runs after prices
    assert "Result of task prices: Waiter done" in seen[-1][1]


def test_saved_workflow_runs_with_langgraph():
    pytest.importorskip("langgraph")
    state, _, events = run_compiled(use_graph=True)
    assert state["answer"] == "Combined answer" and events[-1] == "aggregate"


def test_single_output_workflow_still_counts_agent_tokens():
    g = graph(
        [("in", "input", {}), ("a", "agent", {"agent_id": WAITER, "instruction": "Find prices"}),
         ("out", "output", {})],
        [("in", "a"), ("a", "out")],
    )
    compiled = compile_workflow(g)
    deps, _, _ = fake_deps()

    async def run_task(agent_id, prompt):
        return TaskOutcome(ok=True, answer="1800 PKR", prompt_tokens=410, completion_tokens=35)

    deps.run_task = run_task
    asyncio.run(run_saved_plan("Price?", compiled.plan, compiled.agent_for_task, NAMES,
                               compiled.final_task_ids, deps, use_graph=False))
    assert deps.usage == {"prompt_tokens": 410, "completion_tokens": 35}  # no aggregator, still counted
