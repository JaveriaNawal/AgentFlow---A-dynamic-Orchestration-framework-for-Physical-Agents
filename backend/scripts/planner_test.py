"""Test the planner with 10 sample requests and save the results for the report.

Run from the backend folder, with Docker, Ollama and the backend's MCP demo server ready:
    python -m scripts.planner_test              # all 10 requests once
    python -m scripts.planner_test --repeat 3   # each request 3 times (planners are not fully stable)
    python -m scripts.planner_test --only 3 8   # only requests 3 and 8
    python -m scripts.planner_test --repeat 3 --pause 20   # wait 20 s between runs (Gemini free tier limits)

It uses the real agents: General Assistant (calculator, time, word count),
Waiter (demo__menu_lookup) and Code Reviewer (no tools).

For each run it checks:
    plan ok      the planner gave valid JSON (no one task fallback)
    tasks ok     the number of tasks is in the expected range
    agents ok    the expected agents were chosen and no other agent was used
    parallel     independent tasks were put in the same layer (only where expected)
    answer ok    the final answer contains the expected words or numbers

Results are written to docs/planner-test-results.md and docs/planner-test-results.csv.
"""

import argparse
import asyncio
import csv
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

DOCS = Path(__file__).resolve().parents[2] / "docs"

GA, WAITER, REVIEWER = "General Assistant", "Waiter", "Code Reviewer"


@dataclass
class Case:
    number: int
    request: str
    agents: set[str]  # exactly these agents should be used
    answer_has: list[str | tuple[str, ...]]  # every item must be in the answer; a tuple means any one of them
    min_tasks: int = 1
    max_tasks: int = 3
    parallel: bool = False  # True: at least two tasks should run in the same layer
    note: str = ""


CASES = [
    Case(1, "What is 17 * 23?", {GA}, ["391"], max_tasks=1,
         note="one simple maths task"),
    Case(2, "What is the price of chicken karahi?", {WAITER}, ["1800"], max_tasks=1,
         note="one menu task"),
    Case(3, "What do 3 chicken biryanis and 2 kheers cost in total?", {WAITER, GA}, ["2550"],
         min_tasks=2, note="menu then calculator, the main demo"),
    Case(4, "How much does a pizza cost on the menu?", {WAITER}, [("not", "don't", "no pizza", "isn't")], max_tasks=1,
         note="a dish that is not on the menu"),
    Case(5, "How many words are in this sentence: AgentFlow plans tasks and gives them to the best agent",
         {GA}, ["10"], max_tasks=1, note="word count tool"),
    Case(6, "Review this Python code and suggest a fix: def add(a, b): return a - b", {REVIEWER},
         ["a + b"], max_tasks=1, note="code review without tools"),
    Case(7, "Is daal chawal spicy, and how much does it cost?", {WAITER}, ["450"], max_tasks=2,
         note="two facts from one tool"),
    Case(8, "What is the price of kheer? Separately, what is 144 divided by 12?", {WAITER, GA},
         ["300", "12"], min_tasks=2, parallel=True, note="two independent tasks"),
    Case(9, "How many people do 2 chicken karahis serve, and what do they cost together?", {WAITER, GA},
         [("4 people", "four people", "serve 4", "serves 4", "serve: 4", "serves: 4", "people: 4",
          "servings: 4", "4 persons"), "3600"], min_tasks=2,
         note="menu details then calculator for two numbers"),
    Case(10, "Review this code: for i in range(10): print(i). Also, what is 2 to the power of 10?",
         {REVIEWER, GA}, ["1024"], min_tasks=2, parallel=True, note="review and maths in parallel"),
]


@dataclass
class Result:
    case: int
    attempt: int
    status: str
    plan_ok: bool
    tasks: int
    tasks_ok: bool
    agents_used: str
    agents_ok: bool
    parallel_ok: bool | None
    answer_ok: bool
    passed: bool
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    answer: str
    problems: list[str] = field(default_factory=list)
    run_id: str = ""


def plain(text: str) -> str:
    """Lower case text without the bold and code marks that models add, such as **Servings:** 4."""
    return text.replace("*", "").replace("`", "").lower()


def contains(answer: str, item: str | tuple[str, ...]) -> bool:
    options = item if isinstance(item, tuple) else (item,)
    return any(plain(option) in plain(answer) for option in options)


def check(case: Case, attempt: int, run: dict) -> Result:
    """Score one finished run. `run` is the run as a dict with its steps (like GET /runs/{id})."""
    steps = {s["step_type"]: s for s in run.get("steps", []) if s["step_type"] in ("plan", "assign", "aggregate")}
    plan = (steps.get("plan") or {}).get("output", {}).get("plan", {})
    tasks = plan.get("tasks", [])
    layers = plan.get("layers", [])
    assignments = (steps.get("assign") or {}).get("output", {}).get("assignments", [])
    used = {a["agent_name"] for a in assignments}
    answer = run.get("output") or ""
    problems: list[str] = []

    plan_ok = bool(tasks) and not plan.get("fallback_reason")
    if not plan_ok:
        problems.append(f"planner fallback: {plan.get('fallback_reason')}")
    tasks_ok = case.min_tasks <= len(tasks) <= case.max_tasks
    if not tasks_ok:
        problems.append(f"{len(tasks)} tasks, expected {case.min_tasks} to {case.max_tasks}")
    agents_ok = used == case.agents
    if not agents_ok:
        missing, extra = case.agents - used, used - case.agents
        if missing:
            problems.append(f"missing agents: {', '.join(sorted(missing))}")
        if extra:
            problems.append(f"extra agents: {', '.join(sorted(extra))}")
    parallel_ok = None
    if case.parallel:
        parallel_ok = any(len(layer) >= 2 for layer in layers)
        if not parallel_ok:
            problems.append("independent tasks did not run in parallel")
    answer_ok = run.get("status") == "succeeded" and all(contains(answer, item) for item in case.answer_has)
    if not answer_ok:
        problems.append(f"answer does not contain {case.answer_has}")

    passed = plan_ok and tasks_ok and agents_ok and answer_ok and parallel_ok is not False
    return Result(
        case=case.number,
        attempt=attempt,
        status=run.get("status", ""),
        plan_ok=plan_ok,
        tasks=len(tasks),
        tasks_ok=tasks_ok,
        agents_used=", ".join(sorted(used)),
        agents_ok=agents_ok,
        parallel_ok=parallel_ok,
        answer_ok=answer_ok,
        passed=passed,
        latency_ms=int(run.get("latency_ms") or 0),
        prompt_tokens=int(run.get("prompt_tokens") or 0),
        completion_tokens=int(run.get("completion_tokens") or 0),
        answer=answer.replace("\n", " ")[:200],
        problems=problems,
        run_id=str(run.get("id", "")),
    )


def summary(results: list[Result]) -> dict:
    n = len(results) or 1

    def share(attr: str) -> str:
        return f"{sum(bool(getattr(r, attr)) for r in results)}/{len(results)}"

    parallel = [r for r in results if r.parallel_ok is not None]
    latencies = sorted(r.latency_ms for r in results)
    return {
        "runs": len(results),
        "passed": share("passed"),
        "plan ok": share("plan_ok"),
        "tasks ok": share("tasks_ok"),
        "agents ok": share("agents_ok"),
        "parallel ok": f"{sum(bool(r.parallel_ok) for r in parallel)}/{len(parallel)}",
        "answer ok": share("answer_ok"),
        "average latency (s)": round(sum(latencies) / n / 1000, 1),
        "median latency (s)": round(latencies[len(latencies) // 2] / 1000, 1) if latencies else 0,
        "average tokens": round(sum(r.prompt_tokens + r.completion_tokens for r in results) / n),
    }


def yes(value: bool | None) -> str:
    return "-" if value is None else ("yes" if value else "NO")


def write_reports(results: list[Result], started: datetime, planner: str) -> tuple[Path, Path]:
    DOCS.mkdir(exist_ok=True)
    md_path, csv_path = DOCS / "planner-test-results.md", DOCS / "planner-test-results.csv"
    cases = {c.number: c for c in CASES}
    lines = [
        "# Planner test results",
        "",
        f"Run on {started:%d %b %Y %H:%M} with planner model {planner}. "
        "Made by `python -m scripts.planner_test`.",
        "",
        "## Summary",
        "",
        "| Measure | Value |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in summary(results).items()],
        "",
        "## Each run",
        "",
        "| # | Request | Tasks | Agents used | Plan | Agents | Parallel | Answer | Passed | Time (s) | Tokens |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.case}.{r.attempt} | {cases[r.case].request.replace('|', '/')} | {r.tasks} | {r.agents_used} "
            f"| {yes(r.plan_ok)} | {yes(r.agents_ok)} | {yes(r.parallel_ok)} | {yes(r.answer_ok)} "
            f"| {yes(r.passed)} | {r.latency_ms / 1000:.1f} | {r.prompt_tokens + r.completion_tokens} |"
        )
    failed = [r for r in results if not r.passed]
    lines += ["", "## Problems", ""]
    lines += [f"- {r.case}.{r.attempt}: {'; '.join(r.problems)}. Answer: {r.answer}" for r in failed] or ["- None"]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        rows = [{**asdict(r), "problems": "; ".join(r.problems)} for r in results]
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["case"])
        writer.writeheader()
        writer.writerows(rows)
    return md_path, csv_path


async def run_case(case: Case, attempt: int) -> Result:
    from app.api.runs import _run_out
    from app.db.session import SessionLocal
    from app.orchestrator.service import run_orchestration

    async with SessionLocal() as session:
        start = time.perf_counter()
        try:
            run_id = await run_orchestration(session, case.request)
            run = (await _run_out(session, run_id)).model_dump(mode="json")
        except Exception as exc:  # report it and go on with the next request
            run = {"status": "failed", "output": f"{exc.__class__.__name__}: {exc}",
                   "latency_ms": int((time.perf_counter() - start) * 1000)}
        return check(case, attempt, run)


async def planner_name() -> str:
    from app.db.session import SessionLocal
    from app.orchestrator.service import pick_planner_model

    async with SessionLocal() as session:
        try:
            model = await pick_planner_model(session, None)
            return f"{model.provider.name}/{model.model_name}"
        except Exception:
            return "unknown"


async def main(repeat: int, only: list[int] | None, pause: float = 0) -> None:
    from app.db.models import Agent
    from app.db.session import SessionLocal

    async with SessionLocal() as session:
        active = set((await session.scalars(select(Agent.name).where(Agent.status == "active"))).all())
    needed = {GA, WAITER, REVIEWER}
    if needed - active:
        print(f"These agents are missing or not active: {', '.join(sorted(needed - active))}")
        return
    extra = active - needed
    if extra:
        print(f"Note: other active agents may also be chosen: {', '.join(sorted(extra))}")

    started = datetime.now()
    planner = await planner_name()
    print(f"Planner model: {planner}\n")
    results: list[Result] = []
    for case in CASES:
        if only and case.number not in only:
            continue
        for attempt in range(1, repeat + 1):
            if results and pause:
                await asyncio.sleep(pause)  # stay under the planner model's requests per minute limit
            print(f"[{case.number}.{attempt}] {case.request}")
            result = await run_case(case, attempt)
            results.append(result)
            mark = "PASS" if result.passed else "FAIL"
            print(f"    {mark} in {result.latency_ms / 1000:.1f} s, {result.tasks} tasks, agents: {result.agents_used}")
            print(f"    answer: {result.answer[:120]}")
            for problem in result.problems:
                print(f"    problem: {problem}")

    print("\nSummary")
    for key, value in summary(results).items():
        print(f"    {key}: {value}")
    md_path, csv_path = write_reports(results, started, planner)
    print(f"\nSaved {md_path} and {csv_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test the planner with 10 sample requests")
    parser.add_argument("--repeat", type=int, default=1, help="how many times to run each request")
    parser.add_argument("--only", type=int, nargs="*", help="numbers of the requests to run")
    parser.add_argument("--pause", type=float, default=0, help="seconds to wait between runs")
    args = parser.parse_args()
    asyncio.run(main(max(1, args.repeat), args.only, max(0.0, args.pause)))
