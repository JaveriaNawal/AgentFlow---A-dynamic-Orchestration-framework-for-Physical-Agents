"""Tests for agent groups: fixed plans, running a group and the lead planning among members."""

import asyncio
import json
import uuid

import pytest

from app.groups.plans import Member, fixed_group_plan
from app.llm.adapter import ChatResult
from app.orchestrator.assigner import AgentProfile
from app.orchestrator.engine import OrchestratorDeps, TaskOutcome, run_saved_plan, run_without_graph

WAITER = Member(str(uuid.uuid4()), "Waiter", "Find the prices of the dishes")
HELPER = Member(str(uuid.uuid4()), "General Assistant", "Calculate the total with the calculator")
REVIEWER = Member(str(uuid.uuid4()), "Code Reviewer", "")


def test_sequential_group_runs_members_in_order():
    gp = fixed_group_plan("sequential", [WAITER, HELPER])
    assert gp.plan["layers"] == [["m1"], ["m2"]]
    assert gp.final_task_ids == ["m2"]  # the last member gives the answer
    assert gp.plan["tasks"][1]["description"] == "Calculate the total with the calculator"


def test_parallel_group_runs_members_together_and_combines():
    gp = fixed_group_plan("parallel", [WAITER, HELPER, REVIEWER])
    assert gp.plan["layers"] == [["m1", "m2", "m3"]]
    assert gp.final_task_ids == ["m1", "m2", "m3"]


def test_member_without_role_gets_a_default_instruction():
    gp = fixed_group_plan("parallel", [REVIEWER])
    assert "Code Reviewer" in gp.plan["tasks"][0]["description"]


def test_hierarchical_groups_have_no_fixed_plan():
    with pytest.raises(ValueError):
        fixed_group_plan("hierarchical", [WAITER])


def fake_deps(agents, planner_text="{}"):
    seen = {"tasks": [], "planner_prompts": []}

    async def plan_model(messages):
        if "combine the results" in messages[0]["content"]:
            return ChatResult("fake", "lead", "Lead's combined answer", 40, 15, 5)
        seen["planner_prompts"].append(messages[1]["content"])
        return ChatResult("fake", "lead", planner_text, 60, 25, 5)

    async def run_task(agent_id, prompt):
        name = next(a.name for a in agents if str(a.id) == str(agent_id))
        seen["tasks"].append((name, prompt))
        return TaskOutcome(ok=True, answer=f"{name}: done", prompt_tokens=100, completion_tokens=10)

    return OrchestratorDeps(agents=agents, plan_model=plan_model, run_task=run_task), seen


def test_sequential_group_passes_each_result_on():
    gp = fixed_group_plan("sequential", [WAITER, HELPER])
    profiles = [AgentProfile(uuid.UUID(m.agent_id), m.name, []) for m in (WAITER, HELPER)]
    deps, seen = fake_deps(profiles)
    names = {m.agent_id: m.name for m in (WAITER, HELPER)}
    state = asyncio.run(run_saved_plan("3 biryanis", gp.plan, gp.agent_for_task, names,
                                       gp.final_task_ids, deps, use_graph=False, reason="member"))
    assert state["answer"] == "General Assistant: done"  # last member, no combining call
    assert "Result of task m1: Waiter: done" in seen["tasks"][1][1]
    assert deps.usage == {"prompt_tokens": 200, "completion_tokens": 20}


def test_hierarchical_lead_only_plans_among_its_members():
    outsider = AgentProfile(uuid.uuid4(), "Outsider", ["coding"])
    members = [
        AgentProfile(uuid.UUID(WAITER.agent_id), "Waiter", ["menu"], "Role in this team: find prices.",
                     tools=["demo__menu_lookup"]),
        AgentProfile(uuid.UUID(HELPER.agent_id), "General Assistant", ["general"], tools=["calculator"]),
    ]
    plan = json.dumps({"tasks": [
        {"id": "t1", "description": "Find the prices", "capability": "menu", "depends_on": []},
        {"id": "t2", "description": "Calculate the total", "capability": "general", "depends_on": ["t1"]},
    ]})
    deps, seen = fake_deps(members, planner_text=plan)  # the run only knows the members
    state = asyncio.run(run_without_graph("Prices and total", deps))

    assert state["answer"] == "Lead's combined answer"
    assert outsider.name not in seen["planner_prompts"][0]
    assert "Role in this team: find prices." in seen["planner_prompts"][0]
    assert [name for name, _ in seen["tasks"]] == ["Waiter", "General Assistant"]


def test_group_api_rules():
    pytest.importorskip("fastapi")
    from pydantic import ValidationError

    from app.api.groups import GroupCreate

    agent = str(uuid.uuid4())
    with pytest.raises(ValidationError, match="lead_agent_id"):
        GroupCreate(name="Team", coordination="hierarchical", members=[{"agent_id": agent}])
    with pytest.raises(ValidationError, match="only once"):
        GroupCreate(name="Team", members=[{"agent_id": agent}, {"agent_id": agent}])
    with pytest.raises(ValidationError):
        GroupCreate(name="Team", members=[])
