"""Scoring of the planner test script. No database or model is needed."""

from scripts.planner_test import CASES, check, summary


def make_run(tasks, layers, agents, output, status="succeeded", fallback=None):
    return {
        "id": "r1",
        "status": status,
        "output": output,
        "latency_ms": 9000,
        "prompt_tokens": 2000,
        "completion_tokens": 200,
        "steps": [
            {"step_type": "plan", "output": {"plan": {
                "tasks": [{"id": t} for t in tasks], "layers": layers, "fallback_reason": fallback}}},
            {"step_type": "assign", "output": {"assignments": [{"agent_name": a} for a in agents]}},
            {"step_type": "aggregate", "output": {}},
        ],
    }


def case(number):
    return next(c for c in CASES if c.number == number)


def test_there_are_ten_cases_with_unique_numbers():
    assert sorted(c.number for c in CASES) == list(range(1, 11))


def test_main_demo_passes():
    run = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"], "It costs 2550 PKR.")
    result = check(case(3), 1, run)
    assert result.passed and result.problems == []


def test_wrong_total_fails_on_answer():
    run = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"], "It costs 7650 PKR.")
    result = check(case(3), 1, run)
    assert not result.passed and not result.answer_ok and result.agents_ok


def test_missing_and_extra_agents_are_named():
    run = make_run(["t1"], [["t1"]], ["Code Reviewer"], "2550 PKR")
    result = check(case(3), 1, run)
    assert "missing agents: General Assistant, Waiter" in result.problems
    assert "extra agents: Code Reviewer" in result.problems


def test_independent_tasks_must_be_parallel():
    run = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"], "Kheer is 300 PKR and 144/12 = 12")
    result = check(case(8), 1, run)
    assert result.parallel_ok is False and not result.passed


def test_planner_fallback_fails():
    run = make_run(["t1"], [["t1"]], ["General Assistant"], "391", fallback="Planner model failed")
    result = check(case(1), 1, run)
    assert not result.plan_ok and not result.passed


def test_summary_counts():
    good = check(case(1), 1, make_run(["t1"], [["t1"]], ["General Assistant"], "17 * 23 = 391"))
    bad = check(case(1), 2, make_run(["t1"], [["t1"]], ["General Assistant"], "390"))
    s = summary([good, bad])
    assert s["passed"] == "1/2" and s["answer ok"] == "1/2" and s["average tokens"] == 2200


def test_any_of_several_words_is_enough():
    run = make_run(["t1"], [["t1"]], ["Waiter"], "Sorry, we don't have a pizza on the menu.")
    assert check(case(4), 1, run).answer_ok


def test_people_count_must_be_right():
    wrong = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"],
                     "2 chicken karahis serve 2 people and cost 3600 PKR together.")
    right = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"],
                     "2 chicken karahis serve 4 people and cost 3600 PKR together.")
    assert not check(case(9), 1, wrong).answer_ok
    assert check(case(9), 1, right).answer_ok


def test_bold_labels_are_accepted():
    for text in (
        "**Servings:** 4 people **Cost:** PKR 3600",
        "**Price for 2 chicken karahis:** PKR 3600 **Number of people 2 chicken karahis serve:** 4",
    ):
        run = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"], text)
        assert check(case(9), 1, run).answer_ok, text


def test_wrong_karahi_numbers_still_fail():
    for text in (
        "2 chicken karahis serve 4 people and cost 3604 PKR together.",
        "2 chicken karahis serve 4 people and cost PKR 7200 together.",
        "**Servings:** 2 people **Cost:** PKR 3600",
    ):
        run = make_run(["t1", "t2"], [["t1"], ["t2"]], ["Waiter", "General Assistant"], text)
        assert not check(case(9), 1, run).answer_ok, text
