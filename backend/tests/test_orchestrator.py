"""Tests for the orchestrator with fake models and agents (no database, no model server)."""

import asyncio
import json
import time
import uuid

import pytest

from app.llm.adapter import ChatResult
from app.orchestrator.assigner import AgentProfile, assign
from app.orchestrator.engine import (
    OrchestratorDeps,
    TaskOutcome,
    run_without_graph,
    task_prompt,
    tool_fact,
)
from app.orchestrator.plan import PlanError, Task, order_tasks, parse_plan, plan_from_text

CODER = AgentProfile(uuid.uuid4(), "Code Writer", ["coding"], "Writes Python code", 0.0, 900)
REVIEWER = AgentProfile(uuid.uuid4(), "Code Reviewer", ["review", "coding"], "Reviews code for bugs", 0.4, 1500)
HELPER = AgentProfile(uuid.uuid4(), "General Assistant", ["general", "qa"], "Answers questions", 0.0, 800,
                      tools=["calculator", "get_current_time"])
WAITER = AgentProfile(uuid.uuid4(), "Waiter", ["ordering", "menu"], "Answers menu questions", 0.0, 900,
                      tools=["demo__menu_lookup"])
AGENTS = [CODER, REVIEWER, HELPER, WAITER]


def plan_json(*tasks):
    return json.dumps({"tasks": [
        {"id": tid, "description": desc, "capability": cap, "depends_on": deps}
        for tid, desc, cap, deps in tasks
    ]})


# ---------- Plans ----------

def test_plan_inside_code_fences_is_read():
    text = "Here is the plan:\n```json\n" + plan_json(("t1", "Write code", "coding", [])) + "\n```"
    assert parse_plan(text)[0].capability == "coding"


def test_independent_tasks_share_a_layer():
    tasks = [Task("a", "x"), Task("b", "y"), Task("c", "z", depends_on=["a", "b"])]
    assert order_tasks(tasks) == [["a", "b"], ["c"]]


def test_cycle_is_found():
    tasks = [Task("a", "x", depends_on=["b"]), Task("b", "y", depends_on=["a"])]
    with pytest.raises(PlanError, match="cycle"):
        order_tasks(tasks)


def test_unknown_dependency_is_found():
    with pytest.raises(PlanError, match="unknown"):
        order_tasks([Task("a", "x", depends_on=["zzz"])])


def test_too_many_tasks_fall_back_to_one_task():
    many = plan_json(*[(f"t{i}", f"step {i}", "general", []) for i in range(10)])
    plan = plan_from_text(many, "Big request", max_tasks=8)
    assert len(plan.tasks) == 1 and plan.tasks[0].description == "Big request"
    assert "limit is 8" in plan.fallback_reason


def test_text_without_json_falls_back_to_one_task():
    plan = plan_from_text("Sorry, I cannot plan that.", "Hello")
    assert plan.layers == [["t1"]] and plan.fallback_reason


# ---------- Assigner ----------

def test_capability_decides_the_agent():
    assert assign("t1", "review", "Review the code for bugs", AGENTS).agent_name == "Code Reviewer"


def test_cheaper_and_faster_agent_wins_a_tie():
    assert assign("t1", "coding", "Write a function", AGENTS).agent_name == "Code Writer"


def test_general_agent_takes_unknown_capabilities():
    assert assign("t1", "translation", "Translate to Urdu", AGENTS).agent_name == "General Assistant"


def test_calculation_goes_to_the_agent_with_the_calculator():
    chosen = assign("t2", "general", "Calculate the total for 3 biryanis and 2 kheers", AGENTS)
    assert chosen.agent_name == "General Assistant" and "calculator" in chosen.reason


def test_menu_question_goes_to_the_waiter():
    assert assign("t1", "ordering", "Find the price of chicken biryani", AGENTS).agent_name == "Waiter"


def test_planner_sees_each_agents_tools():
    from app.orchestrator.engine import planner_messages

    text = planner_messages("Price and total", AGENTS, 6)[1]["content"]
    assert "Waiter: capabilities ['ordering', 'menu']; tools ['demo__menu_lookup']" in text
    assert "maths in its head" in planner_messages("x", AGENTS, 6)[0]["content"]


# ---------- Whole engine ----------

def make_deps(planner_text, fail_agent=None, delay_s=0.0):
    calls = {"planner": 0, "tasks": [], "events": []}

    async def plan_model(messages):
        calls["planner"] += 1
        is_aggregate = "combine the results" in messages[0]["content"]
        text = "Combined: all tasks done." if is_aggregate else planner_text
        return ChatResult("fake", "planner", text, 50, 20, 5)

    async def run_task(agent_id, prompt):
        name = next(a.name for a in AGENTS if a.id == agent_id)
        calls["tasks"].append((name, prompt))
        await asyncio.sleep(delay_s)
        if name == fail_agent:
            return TaskOutcome(ok=False, error="model down")
        return TaskOutcome(ok=True, answer=f"{name} finished", run_id=uuid.uuid4(), latency_ms=10)

    async def on_event(kind, data):
        calls["events"].append(kind)

    deps = OrchestratorDeps(agents=AGENTS, plan_model=plan_model, run_task=run_task, on_event=on_event)
    return deps, calls


def test_full_run_plans_assigns_executes_and_combines():
    text = plan_json(("t1", "Write a sort function", "coding", []), ("t2", "Review it", "review", ["t1"]))
    deps, calls = make_deps(text)
    state = asyncio.run(run_without_graph("Write and review a sort function", deps))

    assert state["answer"] == "Combined: all tasks done." and state["error"] is None
    assert [name for name, _ in calls["tasks"]] == ["Code Writer", "Code Reviewer"]
    assert "Result of task t1: Code Writer finished" in calls["tasks"][1][1]  # t2 sees t1's result
    assert [k for k in calls["events"] if k != "task_started"] == ["plan", "assign", "task", "task", "aggregate"]
    assert deps.usage == {"prompt_tokens": 100, "completion_tokens": 40}  # planner + aggregator


def test_independent_tasks_run_in_parallel():
    text = plan_json(("a", "Write code", "coding", []), ("b", "Answer a question", "qa", []))
    deps, _ = make_deps(text, delay_s=0.5)
    start = time.perf_counter()
    asyncio.run(run_without_graph("Two separate jobs", deps))
    assert time.perf_counter() - start < 0.9  # two 0.5 s tasks together, not one after another


def test_failed_task_skips_its_dependents_but_others_finish():
    text = plan_json(("t1", "Write code", "coding", []), ("t2", "Review it", "review", ["t1"]),
                     ("t3", "Answer a question", "qa", []))
    deps, calls = make_deps(text, fail_agent="Code Writer")
    state = asyncio.run(run_without_graph("Mixed request", deps))
    assert state["results"]["t2"]["error"].startswith("Skipped")
    assert state["results"]["t3"]["ok"]
    assert "Code Reviewer" not in [name for name, _ in calls["tasks"]]


def test_single_task_answer_skips_the_aggregator_model():
    deps, calls = make_deps(plan_json(("t1", "Say hello", "general", [])))
    state = asyncio.run(run_without_graph("Say hello", deps))
    assert state["answer"] == "General Assistant finished"
    assert calls["planner"] == 1  # planner only, no aggregation call


def test_langgraph_graph_gives_the_same_result():
    pytest.importorskip("langgraph")
    from app.orchestrator.engine import orchestrate

    text = plan_json(("t1", "Write a sort function", "coding", []), ("t2", "Review it", "review", ["t1"]))
    deps, calls = make_deps(text)
    state = asyncio.run(orchestrate("Write and review a sort function", deps))
    assert state["answer"] == "Combined: all tasks done."
    assert [k for k in calls["events"] if k != "task_started"] == ["plan", "assign", "task", "task", "aggregate"]


def test_run_tokens_include_every_agent_task():
    text = plan_json(("t1", "Write code", "coding", []), ("t2", "Answer a question", "qa", []))
    deps, _ = make_deps(text)

    async def run_task(agent_id, prompt):
        return TaskOutcome(ok=True, answer="done", prompt_tokens=300, completion_tokens=40)

    deps.run_task = run_task
    asyncio.run(run_without_graph("Two jobs", deps))
    # planner 50 + 20, two tasks 2 x (300 + 40), aggregator 50 + 20
    assert deps.usage == {"prompt_tokens": 700, "completion_tokens": 120}


def test_aggregator_is_told_which_result_is_final():
    text = plan_json(("t1", "Find the prices", "menu", []), ("t2", "Calculate the total", "general", ["t1"]),
                     ("t3", "Review the code", "review", []))
    deps, _ = make_deps(text)
    seen = []
    original = deps.plan_model

    async def spy(messages):
        seen.append(messages)
        return await original(messages)

    deps.plan_model = spy
    asyncio.run(run_without_graph("Prices, total and review", deps))
    summary = seen[-1][1]["content"]  # the aggregator call
    assert "Task t1 (Waiter, INTERMEDIATE, used by task t2)" in summary
    assert "Task t2 (General Assistant, FINAL)" in summary
    assert "the FINAL result is correct" in seen[-1][0]["content"]


def test_aggregate_step_records_its_tokens():
    text = plan_json(("t1", "Write code", "coding", []), ("t2", "Answer a question", "qa", []))
    deps, calls = make_deps(text)
    recorded = {}

    async def on_event(kind, data):
        recorded[kind] = data

    deps.on_event = on_event
    asyncio.run(run_without_graph("Two jobs", deps))
    assert recorded["aggregate"]["prompt_tokens"] == 50 and recorded["aggregate"]["completion_tokens"] == 20


def test_tool_fact_is_one_short_line():
    fact = tool_fact(
        {"tool": "demo__menu_lookup", "arguments": {"dish": "kheer"}},
        {"output": {"dish": "kheer", "price_pkr": 300}},
    )
    assert fact == 'demo__menu_lookup {"dish": "kheer"} -> {"dish": "kheer", "price_pkr": 300}'


def test_next_task_gets_exact_tool_results_from_earlier_task():
    # The real bug: the Waiter wrote subtotals (1950 and 600) as if they were prices,
    # and the next agent multiplied them again (7650).
    task = Task(id="t2", description="Calculate the total", capability="general", depends_on=["t1"])
    results = {
        "t1": {
            "ok": True,
            "answer": "Three chicken biryanis will cost 1950 PKR and two kheers will cost 600 PKR.",
            "tool_facts": [
                'demo__menu_lookup {"dish": "chicken biryani"} -> {"price_pkr": 650}',
                'demo__menu_lookup {"dish": "kheer"} -> {"price_pkr": 300}',
            ],
        }
    }
    prompt = task_prompt("What do 3 chicken biryanis and 2 kheers cost?", task, results)
    assert '"price_pkr": 650' in prompt and '"price_pkr": 300' in prompt
    assert "Trust the exact tool results" in prompt


def test_no_tool_rule_when_earlier_task_used_no_tools():
    task = Task(id="t2", description="Summarise", capability="general", depends_on=["t1"])
    prompt = task_prompt("req", task, {"t1": {"ok": True, "answer": "text", "tool_facts": []}})
    assert "Exact tool results" not in prompt and "Trust the exact" not in prompt
