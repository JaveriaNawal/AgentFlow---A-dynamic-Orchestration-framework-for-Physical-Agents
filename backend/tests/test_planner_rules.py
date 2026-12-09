from app.orchestrator.engine import planner_messages, task_prompt
from app.orchestrator.plan import Task


def planner_system_text() -> str:
    return planner_messages("How many people do 2 karahis serve?", [], 5)[0]["content"]


def test_planner_asks_for_a_separate_calculation_task():
    text = planner_system_text()
    assert "separate calculation task" in text
    assert "one unit only" in text
    assert '{"tasks": [{"id": "t1"' in text  # the JSON example keeps its braces


def test_dependent_task_gets_exact_tool_results_and_no_double_maths():
    task = Task(id="t2", description="Calculate", capability="maths", depends_on=["t1"])
    results = {"t1": {"answer": "Karahi costs 1800 and serves 2", "tool_facts": ["menu -> 1800"]}}
    text = task_prompt("2 karahis", task, results)
    assert "Exact tool results from task t1" in text
    assert "never multiply a result you already have" in text.lower()
