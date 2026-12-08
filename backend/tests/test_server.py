import json

import pytest
from fastapi.testclient import TestClient

import server


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MEMORY_DIR", str(tmp_path))
    monkeypatch.setattr(server, "classify", lambda msg: {"intent": "tfm", "tools": [], "notify": False})
    monkeypatch.setattr(
        server,
        "retrieve",
        lambda *a, **k: [{"text": "t", "source": "tfm/README.md", "title": "TFM", "source_type": "tfm"}],
    )
    monkeypatch.setattr(server, "call_bedrock", lambda conv, msg, block: ("Answer", {}))
    monkeypatch.setattr(server, "iter_bedrock_text", lambda conv, msg, block, usage=None: iter(["An", "swer"]))
    return TestClient(server.app)


def test_health(client):
    assert client.get("/health").json()["status"] == "healthy"


def test_chat_answers_and_keeps_history(client, tmp_path):
    first = client.post("/chat", json={"message": "thesis?"}).json()
    assert first["response"] == "Answer"
    assert first["intent"] == "tfm"
    assert first["sources"][0]["source"] == "tfm/README.md"

    client.post("/chat", json={"message": "more?", "session_id": first["session_id"]})
    stored = json.loads((tmp_path / f"{first['session_id']}.json").read_text())
    assert [m["role"] for m in stored["messages"]] == ["user", "assistant", "user", "assistant"]


def test_stream_sends_text_then_done(client):
    body = client.post("/chat/stream", json={"message": "thesis?"}).text
    events = [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]
    assert "".join(e.get("text", "") for e in events) == "Answer"
    assert events[-1]["done"] is True


def test_notify_without_contact_asks_for_it(client, monkeypatch):
    monkeypatch.setattr(server, "classify", lambda msg: {"intent": "other", "tools": ["notify_owner"], "notify": True})
    blocks = []
    monkeypatch.setattr(server, "call_bedrock", lambda conv, msg, block: (blocks.append(block) or "ok", {}))
    sid = client.post("/chat", json={"message": "tell Esteban to call me"}).json()["session_id"]
    assert server.ASK_CONTACT_NOTE in blocks[0]
    assert server.load_store(sid)["pending_notify"] is True
