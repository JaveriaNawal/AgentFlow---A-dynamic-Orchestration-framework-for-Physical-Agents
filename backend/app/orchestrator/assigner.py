"""Choose the best agent for each task: capability first, then cost and speed.

Score of an agent for a task (higher is better):
    +10  the task's capability is one of the agent's capabilities
    +1   per word shared by the task and the agent's capabilities, tools or description (max 3)
    +3   the task mentions one of the agent's tools (for example "calculate" and calculator)
    -2   times its cost, scaled 0 to 1 against the most expensive agent
    -2   times its average latency, scaled 0 to 1 against the slowest agent
An agent with the capability "general" can take any task when no specialist fits.
"""

import re
import uuid
from dataclasses import asdict, dataclass, field

WORD = re.compile(r"[a-z]{3,}")


@dataclass
class AgentProfile:
    id: uuid.UUID
    name: str
    capabilities: list[str]
    description: str = ""
    cost_per_1m: float = 0.0  # input + output cost of its main model, 0 for local models
    avg_latency_ms: float | None = None  # from its past successful runs
    tools: list[str] = field(default_factory=list)  # names of the tools it may use


@dataclass
class Assignment:
    task_id: str
    agent_id: uuid.UUID
    agent_name: str
    score: float
    reason: str

    def to_dict(self) -> dict:
        data = asdict(self)
        data["agent_id"] = str(self.agent_id)
        return data


def _words(text: str) -> set[str]:
    """Words cut to 6 letters, so "calculate" and "calculator" count as the same word."""
    return {word[:6] for word in WORD.findall(text.lower().replace("_", " "))}


def score_agent(task_capability: str, task_text: str, agent: AgentProfile,
                max_cost: float, max_latency: float) -> tuple[float, list[str]]:
    score, reasons = 0.0, []
    if task_capability in agent.capabilities:
        score += 10
        reasons.append(f"has the '{task_capability}' capability")
    task_words = _words(task_text)
    tool_hits = [t for t in agent.tools if _words(t) & task_words]
    if tool_hits:
        score += 3
        reasons.append("has the tool " + ", ".join(tool_hits[:2]))
    agent_words = _words(" ".join(agent.capabilities)) | _words(agent.description) | _words(" ".join(agent.tools))
    shared = task_words & agent_words
    if shared:
        score += min(len(shared), 3)
        reasons.append("matches " + ", ".join(sorted(shared)[:3]))
    if max_cost > 0:
        score -= 2 * (agent.cost_per_1m / max_cost)
    if max_latency > 0 and agent.avg_latency_ms is not None:
        score -= 2 * (agent.avg_latency_ms / max_latency)
    if agent.cost_per_1m == 0:
        reasons.append("free local model")
    return score, reasons


def assign(task_id: str, capability: str, description: str, agents: list[AgentProfile]) -> Assignment:
    if not agents:
        raise ValueError("There are no active agents to assign tasks to")
    max_cost = max(a.cost_per_1m for a in agents)
    max_latency = max((a.avg_latency_ms or 0) for a in agents)
    scored = []
    for agent in agents:
        score, reasons = score_agent(capability, description, agent, max_cost, max_latency)
        if score < 10 and "general" in agent.capabilities:
            score += 5  # a general agent is a good backup when no specialist fits
            reasons.append("general purpose agent")
        scored.append((score, agent.name, agent, reasons))
    scored.sort(key=lambda item: (-item[0], item[1]))  # best score, then name for a stable choice
    score, _, best, reasons = scored[0]
    return Assignment(
        task_id=task_id,
        agent_id=best.id,
        agent_name=best.name,
        score=round(score, 2),
        reason="; ".join(reasons) or "best available agent",
    )
