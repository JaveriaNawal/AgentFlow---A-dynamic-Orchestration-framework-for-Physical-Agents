"""The agent loop: model -> tools -> model -> ... -> final answer.

1. Send the conversation and the agent's tools to the model.
2. If the model asks for tools, run them and add their results to the conversation.
3. Repeat until the model answers without asking for a tool, or max_steps is reached.
4. If a model call fails, switch to the next model (the fallback) and try again.

This file has no database code, so it can be tested with fake models and tools.
The runner (runner.py) saves every step to the database through `on_step`.
"""

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from app.llm.adapter import ChatResult
from app.tools.executor import ToolResult

DEFAULT_MAX_STEPS = 6


@dataclass
class ModelChoice:
    """One model the loop may use. The first one is the main model."""

    label: str  # for example "ollama/llama3.1:8b"
    model_id: uuid.UUID | None
    call: Callable[[list[dict], list[dict] | None], Awaitable[ChatResult]]


@dataclass
class StepRecord:
    step_type: str  # model_call or tool_call
    status: str  # succeeded or failed
    input: dict
    output: dict
    latency_ms: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    error: str | None = None
    model_id: uuid.UUID | None = None
    tool_name: str | None = None


@dataclass
class LoopOutcome:
    ok: bool
    answer: str | None
    error: str | None
    steps: list[StepRecord] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model_used: str | None = None


RunTool = Callable[[str, dict], Awaitable[ToolResult]]
OnStep = Callable[[StepRecord], Awaitable[None]]


async def run_agent_loop(
    messages: list[dict],
    models: list[ModelChoice],
    tools: list[dict],
    run_tool: RunTool,
    on_step: OnStep | None = None,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> LoopOutcome:
    conversation = list(messages)
    outcome = LoopOutcome(ok=False, answer=None, error=None)
    model_index = 0

    async def record(step: StepRecord) -> None:
        outcome.steps.append(step)
        if on_step:
            await on_step(step)

    model_calls = 0
    while model_calls < max_steps:
        if model_index >= len(models):
            outcome.error = "All models failed"
            return outcome
        model = models[model_index]
        model_calls += 1

        # ---- 1. Ask the model ----
        try:
            reply = await model.call(conversation, tools or None)
        except Exception as exc:  # any provider problem: try the fallback model
            await record(
                StepRecord(
                    step_type="model_call",
                    status="failed",
                    input={"model": model.label, "message_count": len(conversation)},
                    output={},
                    error=f"{exc.__class__.__name__}: {str(exc)[:300]}",
                    model_id=model.model_id,
                )
            )
            model_index += 1
            continue

        outcome.prompt_tokens += reply.prompt_tokens
        outcome.completion_tokens += reply.completion_tokens
        outcome.model_used = model.label
        await record(
            StepRecord(
                step_type="model_call",
                status="succeeded",
                input={"model": model.label, "messages": list(conversation)},
                output={
                    "text": reply.text,
                    "tool_calls": [
                        {"name": c.name, "arguments": c.arguments} for c in reply.tool_calls
                    ],
                },
                latency_ms=reply.latency_ms,
                prompt_tokens=reply.prompt_tokens,
                completion_tokens=reply.completion_tokens,
                model_id=model.model_id,
            )
        )

        # ---- 2. No tool calls: this is the final answer ----
        if not reply.tool_calls:
            outcome.ok = True
            outcome.answer = reply.text
            return outcome

        # ---- 3. Run every tool the model asked for ----
        conversation.append(
            {
                "role": "assistant",
                "content": reply.text or None,
                "tool_calls": [c.to_openai() for c in reply.tool_calls],
            }
        )
        for call in reply.tool_calls:
            if call.parse_error:
                result = ToolResult(tool=call.name, ok=False, error=call.parse_error)
            else:
                result = await run_tool(call.name, call.arguments)
            await record(
                StepRecord(
                    step_type="tool_call",
                    status="succeeded" if result.ok else "failed",
                    input={"tool": call.name, "arguments": call.arguments},
                    output={"output": result.output} if result.ok else {},
                    latency_ms=result.latency_ms,
                    error=result.error,
                    tool_name=call.name,
                )
            )
            tool_content = result.output if result.ok else {"error": result.error}
            conversation.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(tool_content, default=str),
                }
            )

    outcome.error = f"Stopped after {max_steps} model calls without a final answer"
    return outcome
