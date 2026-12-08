"""Live progress with Server Sent Events. No database or model is needed."""

import asyncio
import json
import uuid

from fastapi import HTTPException

from app.api.streaming import run_events, sse_event
from app.orchestrator.assigner import AgentProfile
from app.orchestrator.engine import OrchestratorDeps, TaskOutcome, run_without_graph
from app.llm.adapter import ChatResult


class FakeSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def parse(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        if chunk.startswith(":"):
            continue
        kind_line, data_line = chunk.strip().split("\n")
        events.append((kind_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return events


async def collect(start, keep_alive_s=5.0) -> list[str]:
    run_id = uuid.uuid4()

    async def read_run(session, rid):
        return {"id": str(rid), "status": "succeeded"}

    async def wrapped(session, listener):
        await start(session, listener)
        return run_id

    return [c async for c in run_events(wrapped, read_run, session_factory=FakeSession, keep_alive_s=keep_alive_s)]


def test_sse_event_format():
    assert sse_event("plan", {"a": 1}) == 'event: plan\ndata: {"a": 1}\n\n'


def test_events_arrive_in_order_and_end_with_done():
    async def start(session, listener):
        await listener("run_started", {"run_id": "r1"})
        await listener("plan", {"step_index": 1})
        await listener("task", {"step_index": 3, "answer": "2550 PKR"})

    events = parse(asyncio.run(collect(start)))
    assert [k for k, _ in events] == ["run_started", "plan", "task", "done"]
    assert events[2][1]["answer"] == "2550 PKR"
    assert events[-1][1]["status"] == "succeeded"


def test_http_error_becomes_error_event():
    async def start(session, listener):
        raise HTTPException(status_code=400, detail="This group has no members")

    events = parse(asyncio.run(collect(start)))
    assert events == [("error", {"detail": "This group has no members", "status_code": 400})]


def test_crash_becomes_error_event():
    async def start(session, listener):
        raise RuntimeError("boom")

    events = parse(asyncio.run(collect(start)))
    assert events[0][0] == "error" and "boom" in events[0][1]["detail"]


def test_keep_alive_comment_while_waiting():
    async def start(session, listener):
        await asyncio.sleep(0.12)

    chunks = asyncio.run(collect(start, keep_alive_s=0.05))
    assert any(c.startswith(": keep alive") for c in chunks)
    assert parse(chunks)[-1][0] == "done"


def test_engine_tells_when_a_task_starts():
    agent = AgentProfile(id=uuid.uuid4(), name="General Assistant", capabilities=["general"])
    seen: list[str] = []

    async def plan_model(messages):
        text = messages[-1]["content"]
        if "Available agents" in text:
            return ChatResult(text='{"tasks": [{"id": "t1", "description": "Say hi", "capability": "general", "depends_on": []}]}')
        return ChatResult(text="hi")

    async def run_task(agent_id, prompt):
        return TaskOutcome(ok=True, answer="hi")

    async def on_event(kind, data):
        seen.append(kind)

    deps = OrchestratorDeps(agents=[agent], plan_model=plan_model, run_task=run_task, on_event=on_event)
    asyncio.run(run_without_graph("Say hi", deps))
    assert seen.index("task_started") < seen.index("task")
