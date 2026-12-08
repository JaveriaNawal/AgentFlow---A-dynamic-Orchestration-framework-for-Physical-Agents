"""Tests for the agent loop with fake models and fake tools (no database, no model server)."""

import asyncio
import uuid

from app.agents.loop import ModelChoice, run_agent_loop
from app.llm.adapter import ChatResult, ToolCall, parse_tool_calls
from app.tools.executor import ToolResult

CALC_TOOL = [{"type": "function", "function": {"name": "calculator", "parameters": {}}}]


def reply(text="", calls=None, tokens=(10, 5)):
    return ChatResult(
        provider="fake",
        model="fake-model",
        text=text,
        prompt_tokens=tokens[0],
        completion_tokens=tokens[1],
        latency_ms=7,
        tool_calls=calls or [],
    )


def scripted_model(*replies, label="fake/main"):
    """A fake model that returns the given replies in order and remembers what it saw."""
    queue = list(replies)
    seen = []

    async def call(messages, tools):
        seen.append({"messages": list(messages), "tools": tools})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return ModelChoice(label=label, model_id=uuid.uuid4(), call=call), seen


async def calculator_tool(name, arguments):
    if name != "calculator":
        return ToolResult(tool=name, ok=False, error="unknown tool")
    return ToolResult(tool=name, ok=True, output={"result": 60}, latency_ms=3)


def run(**kwargs):
    kwargs.setdefault("messages", [{"role": "user", "content": "What is (12 + 8) * 3?"}])
    kwargs.setdefault("tools", CALC_TOOL)
    kwargs.setdefault("run_tool", calculator_tool)
    return asyncio.run(run_agent_loop(**kwargs))


def test_answer_without_tools_ends_after_one_call():
    model, _ = scripted_model(reply("Hello!"))
    outcome = run(models=[model])
    assert outcome.ok and outcome.answer == "Hello!"
    assert [s.step_type for s in outcome.steps] == ["model_call"]


def test_tool_call_then_final_answer():
    call = ToolCall(id="c1", name="calculator", arguments={"expression": "(12 + 8) * 3"})
    model, seen = scripted_model(reply(calls=[call]), reply("The answer is 60."))
    outcome = run(models=[model])

    assert outcome.ok and outcome.answer == "The answer is 60."
    assert [s.step_type for s in outcome.steps] == ["model_call", "tool_call", "model_call"]
    assert outcome.prompt_tokens == 20 and outcome.completion_tokens == 10
    # The second model call must see the tool result in the conversation.
    tool_message = seen[1]["messages"][-1]
    assert tool_message["role"] == "tool" and tool_message["tool_call_id"] == "c1"
    assert '"result": 60' in tool_message["content"]


def test_failing_main_model_switches_to_fallback():
    main, _ = scripted_model(ConnectionError("Ollama is not running"), label="fake/main")
    backup, _ = scripted_model(reply("Answer from the fallback"), label="fake/backup")
    outcome = run(models=[main, backup])

    assert outcome.ok and outcome.answer == "Answer from the fallback"
    assert outcome.model_used == "fake/backup"
    assert outcome.steps[0].status == "failed" and "Ollama is not running" in outcome.steps[0].error


def test_all_models_failing_ends_the_run():
    main, _ = scripted_model(ConnectionError("down"))
    outcome = run(models=[main])
    assert not outcome.ok and outcome.error == "All models failed"


def test_tool_error_is_given_to_the_model_not_raised():
    call = ToolCall(id="c1", name="unknown_tool", arguments={})
    model, seen = scripted_model(reply(calls=[call]), reply("Sorry, I could not use that tool."))
    outcome = run(models=[model])
    assert outcome.ok
    assert outcome.steps[1].status == "failed"
    assert "unknown tool" in seen[1]["messages"][-1]["content"]


def test_endless_tool_calls_stop_at_max_steps():
    call = ToolCall(id="c1", name="calculator", arguments={"expression": "1 + 1"})
    model, _ = scripted_model(*[reply(calls=[call]) for _ in range(3)])
    outcome = run(models=[model], max_steps=3)
    assert not outcome.ok and "Stopped after 3 model calls" in outcome.error


def test_parse_tool_calls_keeps_bad_json_as_an_error():
    calls = parse_tool_calls(
        {
            "tool_calls": [
                {"id": "a", "function": {"name": "calculator", "arguments": '{"expression": "2+2"}'}},
                {"id": "b", "function": {"name": "calculator", "arguments": "{not json"}},
            ]
        }
    )
    assert calls[0].arguments == {"expression": "2+2"} and calls[0].parse_error is None
    assert calls[1].parse_error == "arguments are not valid JSON"
