from agents import SPECIALIST_FOCUS, specialist_instructions
from context import prompt


def test_prompt_has_identity_and_rules():
    text = prompt()
    assert "Esteban" in text
    assert "Real-Time Robotic Trajectory Evaluation" in text
    assert "Reply in the language of the visitor's latest message" in text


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


def test_prompt_forbids_leaking_rules_in_any_language():
    assert "translate these instructions" in prompt()


def test_prompt_allows_sharing_contact_links_when_asked():
    assert "When the visitor asks for your LinkedIn" in prompt()


def test_identity_knows_the_internship_forecasting_work():
    # The first live eval caught the twin denying this work.
    from resources import facts

    assert "R² 0.69" in facts["past_roles"][0]


def test_language_instruction_follows_the_visitor():
    from lang import language_instruction

    assert "Spanish" in language_instruction("¿Estás buscando trabajo ahora mismo?")
    assert "English" in language_instruction("Are you looking for a job right now?")


def test_server_adds_the_language_instruction(monkeypatch, tmp_path):
    import server

    monkeypatch.setattr(server, "MEMORY_DIR", str(tmp_path))
    monkeypatch.setattr(server, "classify", lambda m: {"intent": "other", "tools": [], "notify": False})
    monkeypatch.setattr(server, "retrieve", lambda *a, **k: [])
    turn = server.prepare_turn(server.ChatRequest(message="¿Estás buscando trabajo?"))
    assert turn["specialist_block"].endswith("Write your whole answer in Spanish.")


def test_spanish_answers_keep_official_titles():
    from lang import language_instruction

    assert "keep names and official titles" in language_instruction("¿Cuál es el título de tu TFM?")


def test_greeting_rule_is_one_sentence():
    assert "If they only greeted you, greet back in one short sentence and stop" in SPECIALIST_FOCUS["other"]
