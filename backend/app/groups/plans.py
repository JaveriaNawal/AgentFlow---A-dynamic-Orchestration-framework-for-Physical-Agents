"""Turn an agent group into a plan the orchestration engine can run.

- sequential: one task per member, each depending on the one before; the last gives the answer
- parallel: one task per member, all independent; all answers are combined
- hierarchical: no fixed plan. The lead agent's model plans among the members only
  (see service.run_group), so this file only handles the two fixed kinds.
"""

from dataclasses import dataclass

from app.orchestrator.plan import Plan, Task, order_tasks

MAX_MEMBERS = 12
COORDINATIONS = ("sequential", "parallel", "hierarchical")


@dataclass
class Member:
    agent_id: str
    name: str
    role: str = ""


@dataclass
class GroupPlan:
    plan: dict
    agent_for_task: dict[str, str]
    final_task_ids: list[str]


def _instruction(member: Member) -> str:
    return member.role.strip() or f"Do the part of the request that fits {member.name}"


def fixed_group_plan(coordination: str, members: list[Member]) -> GroupPlan:
    if coordination not in ("sequential", "parallel"):
        raise ValueError("Only sequential and parallel groups have a fixed plan")
    if not members:
        raise ValueError("The group has no members")
    if len(members) > MAX_MEMBERS:
        raise ValueError(f"A group can have at most {MAX_MEMBERS} members")

    tasks, agent_for_task = [], {}
    for index, member in enumerate(members, start=1):
        task_id = f"m{index}"
        depends = [f"m{index - 1}"] if coordination == "sequential" and index > 1 else []
        tasks.append(Task(id=task_id, description=_instruction(member), capability="group", depends_on=depends))
        agent_for_task[task_id] = member.agent_id

    final = [tasks[-1].id] if coordination == "sequential" else [t.id for t in tasks]
    plan = Plan(tasks=tasks, layers=order_tasks(tasks, MAX_MEMBERS))
    return GroupPlan(plan=plan.to_dict(), agent_for_task=agent_for_task, final_task_ids=final)
