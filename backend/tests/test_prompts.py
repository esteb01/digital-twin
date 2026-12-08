from agents import SPECIALIST_FOCUS, specialist_instructions
from context import prompt


def test_prompt_has_identity_and_rules():
    text = prompt()
    assert "Esteban" in text
    assert "Real-Time Robotic Trajectory Evaluation" in text
    assert "Reply in the language the visitor writes in" in text


def test_no_prompt_says_open_to_work_in_general():
    texts = [prompt()] + list(SPECIALIST_FOCUS.values())
    for text in texts:
        assert "open to opportunities in general" not in text
        assert "open to work in general" not in text.lower()


def test_availability_is_ai_ml():
    assert "AI / ML Engineer roles" in prompt()
    assert "AI / ML Engineer roles" in SPECIALIST_FOCUS["experience"]


def test_specialist_block_includes_docs_and_tool_notes():
    block = specialist_instructions("tfm", "DOCS", "NOTES")
    assert "DOCS" in block and "NOTES" in block


def test_unknown_intent_falls_back_to_other():
    assert specialist_instructions("nope", "x").startswith(SPECIALIST_FOCUS["other"])
