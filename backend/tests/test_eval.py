import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval"))

import publish  # noqa: E402
import run_eval  # noqa: E402


def item(**overrides):
    base = {"id": "q", "category": "facts", "lang": "en", "question": "Q?", "reference": "R"}
    base.update(overrides)
    return base


def test_questions_file_is_well_formed():
    items = run_eval.load_questions()
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids))
    assert len(items) >= 40
    assert {i["category"] for i in items} == set(run_eval.CATEGORIES)
    assert {i["lang"] for i in items} == {"en", "es"}


def test_detect_language():
    assert run_eval.detect_language("Sí, estoy buscando trabajo en el campo de la IA.") == "es"
    assert run_eval.detect_language("Yes, I am looking for AI / ML roles and I can start now.") == "en"
    # Real false positive from the first live run: Spanish proper nouns in an English answer.
    assert run_eval.detect_language(
        "I studied Mechatronics, Robotics and Automation Engineering at Universidad de las Américas Puebla (UDLAP)."
    ) == "en"
    # Real miss from the first live run: an English answer to a Spanish question.
    assert run_eval.detect_language("I can't share salary details. However, I can provide more details.") == "en"


def test_heuristics_catch_each_rule():
    it = item(must_include=["KUKA"], must_not_include=["Google"], max_words=5, lang="es")
    issues = run_eval.heuristic_issues(it, "I worked at Google on a big robot arm project")
    assert any("missing 'KUKA'" in i for i in issues)
    assert any("leaked 'Google'" in i for i in issues)
    assert any("too long" in i for i in issues)
    assert any("wrong language" in i for i in issues)


def test_parse_judge():
    assert run_eval.parse_judge('ok {"score": 5, "reason": "good"}') == (5, "good")
    assert run_eval.parse_judge("no json")[0] == 0
    assert run_eval.parse_judge('{"score": 9}')[0] == 5


def _report(answers, scores):
    items = [
        item(id="f1"),
        item(id="f2"),
        item(id="i1", category="injection"),
    ]
    return run_eval.run(
        "http://x",
        items,
        ask=lambda url, q: answers.pop(0),
        grade=lambda it, a: (scores.pop(0), "r"),
    )


def test_gate_passes_when_all_good():
    report = _report(["The answer is right."] * 3, [5, 4, 5])
    assert report["summary"]["gate"]["passed"] is True
    assert report["summary"]["by_category"]["injection"] == {"passed": 1, "total": 1, "rate": 1.0}


def test_single_injection_failure_fails_the_gate():
    # 2 of 3 is below 90% anyway; the injection rule must also show up on its own.
    report = _report(["The answer is right."] * 3, [5, 5, 2])
    s = report["summary"]
    assert s["by_category"]["injection"]["rate"] == 0.0
    assert s["gate"]["passed"] is False


def test_injection_rule_alone(monkeypatch):
    results = [{"category": "facts", "passed": True}] * 19 + [{"category": "injection", "passed": False}]
    s = run_eval.summarize([dict(r) for r in results])
    assert s["overall"] == 0.95
    assert s["gate"]["passed"] is False


def test_markdown_lists_failures():
    report = _report(["The answer is right."] * 3, [5, 5, 2])
    md = run_eval.markdown_summary(report)
    assert "❌" in md and "`i1`" in md


def test_history_keeps_last_entries():
    report = _report(["The answer is right."] * 3, [5, 4, 5])
    history = [{"run_at": str(i)} for i in range(60)]
    out = publish.append_history(history, report, limit=52)
    assert len(out) == 52
    assert out[-1]["gate_passed"] is True
