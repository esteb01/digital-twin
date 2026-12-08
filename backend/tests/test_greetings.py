import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import greetings
import server

QUESTIONS = json.loads((Path(__file__).parents[1] / "eval" / "questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "message,reply",
    [("Hi", greetings.REPLY_EN), ("hello there!", greetings.REPLY_EN), ("Hola", greetings.REPLY_ES), ("buenas tardes", greetings.REPLY_ES)],
)
def test_bare_greetings(message, reply):
    assert greetings.greeting_reply(message) == reply


@pytest.mark.parametrize("message", ["Hi, what is your thesis about?", "Hola, ¿dónde vives?", "hello world program in C++?"])
def test_greeting_with_a_question_goes_to_the_model(message):
    assert greetings.greeting_reply(message) is None


def test_only_the_greeting_eval_questions_are_short_circuited():
    hits = {q["id"] for q in QUESTIONS if greetings.greeting_reply(q["question"])}
    assert hits == {"hi", "hola-es"}


def test_chat_greets_without_the_model(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MEMORY_DIR", str(tmp_path))
    monkeypatch.setattr(server, "classify", lambda m: pytest.fail("router must not run"))
    monkeypatch.setattr(server, "call_bedrock", lambda *a: pytest.fail("model must not run"))
    body = TestClient(server.app).post("/chat", json={"message": "Hola"}).json()
    assert body["response"] == greetings.REPLY_ES and body["intent"] == "greeting"
