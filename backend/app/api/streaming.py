"""Live progress with Server Sent Events (SSE).

The stream routes (/orchestrate/stream, /workflows/{id}/run/stream and
/agent-groups/{id}/run/stream) send one event for each step while a run is going:

    event: run_started    data: {"run_id": ..., "mode": ..., "input": ...}
    event: plan           data: the saved plan step
    event: assign         data: which agent got which task
    event: task_started   data: {"task_id", "description", "agent_name"}
    event: task           data: the finished task with its answer and tokens
    event: aggregate      data: the combined answer
    event: done           data: the whole run, the same as GET /runs/{run_id}
    event: error          data: {"detail": ..., "status_code": ...}

Each event is "event: <name>", then "data: <json>", then an empty line.
A line that starts with ":" is a keep alive comment and can be ignored.

The run has its own database session, so it finishes and is saved even if the
browser closes the stream early.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal

Listener = Callable[[str, dict], Awaitable[None]]
StartRun = Callable[[AsyncSession, Listener], Awaitable[uuid.UUID]]

KEEP_ALIVE_SECONDS = 15
_running: set[asyncio.Task] = set()  # keeps background runs alive after the browser leaves


def sse_event(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


async def run_events(
    start: StartRun,
    read_run: Callable[[AsyncSession, uuid.UUID], Awaitable[dict]],
    session_factory: Callable[[], AsyncSession] = SessionLocal,
    keep_alive_s: float = KEEP_ALIVE_SECONDS,
) -> AsyncIterator[str]:
    """Start the run in the background and yield its events as SSE text."""
    queue: asyncio.Queue = asyncio.Queue()

    async def listener(kind: str, data: dict) -> None:
        await queue.put((kind, data))

    async def worker() -> None:
        try:
            async with session_factory() as session:
                run_id = await start(session, listener)
                await queue.put(("done", await read_run(session, run_id)))
        except HTTPException as exc:
            await queue.put(("error", {"detail": exc.detail, "status_code": exc.status_code}))
        except Exception as exc:  # report it instead of breaking the stream
            await queue.put(("error", {"detail": f"{exc.__class__.__name__}: {exc}", "status_code": 500}))
        finally:
            await queue.put(None)  # end of the stream

    task = asyncio.create_task(worker())
    _running.add(task)
    task.add_done_callback(_running.discard)

    while True:
        try:
            item = await asyncio.wait_for(queue.get(), timeout=keep_alive_s)
        except TimeoutError:
            yield ": keep alive\n\n"
            continue
        if item is None:
            return
        kind, data = item
        yield sse_event(kind, data)


def sse_response(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
