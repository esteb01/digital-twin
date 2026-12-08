import base64
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import observability
import server


def _batch(**overrides):
    started = datetime(2026, 12, 8, 20, 0, 0)
    args = dict(
        session_id="s1",
        message="thesis?",
        response="Answer",
        intent="tfm",
        sources=[{"source": "tfm/README.md"}],
        model="eu.amazon.nova-lite-v1:0",
        usage={"inputTokens": 120, "outputTokens": 30},
        started=started,
        ended=started + timedelta(milliseconds=850),
        tags=["visitor"],
    )
    args.update(overrides)
    return observability.build_batch(**args)


def test_trace_and_generation_carry_the_turn():
    trace, generation = _batch()
    assert trace["type"] == "trace-create" and generation["type"] == "generation-create"
    assert trace["body"]["sessionId"] == "s1"
    assert trace["body"]["metadata"] == {"intent": "tfm", "sources": ["tfm/README.md"], "latency_ms": 850}
    assert generation["body"]["traceId"] == trace["body"]["id"]
    assert generation["body"]["usageDetails"] == {"input": 120, "output": 30}


def test_no_generation_when_no_model_ran():
    assert [e["type"] for e in _batch(model=None)] == ["trace-create"]


def test_batch_holds_no_ip_or_headers():
    text = json.dumps(_batch())
    for word in ("ip", "x-forwarded-for", "user-agent", "headers"):
        assert f'"{word}"' not in text.lower()


def test_disabled_without_keys(monkeypatch):
    monkeypatch.setattr(observability, "PUBLIC_KEY", "")
    monkeypatch.setattr(observability.urllib.request, "urlopen", lambda *a, **k: pytest.fail("must not send"))
    observability.record_turn(**dict(
        session_id="s", message="m", response="r", intent="other", sources=[], model=None,
        usage={}, started=datetime.now(), ended=datetime.now(), tags=[],
    ))


def test_send_failure_is_swallowed(monkeypatch):
    monkeypatch.setattr(observability, "PUBLIC_KEY", "pk")
    monkeypatch.setattr(observability, "SECRET_KEY", "sk")

    def boom(*a, **k):
        raise observability.urllib.error.URLError("down")

    monkeypatch.setattr(observability.urllib.request, "urlopen", boom)
    observability.record_turn(**dict(
        session_id="s", message="m", response="r", intent="other", sources=[], model=None,
        usage={}, started=datetime.now(), ended=datetime.now(), tags=[],
    ))


class _Reply:
    status = 207

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize("header,tag", [({}, "visitor"), ({"X-Twin-Eval": "1"}, "eval")])
def test_chat_sends_a_tagged_trace(monkeypatch, tmp_path, header, tag):
    monkeypatch.setattr(observability, "PUBLIC_KEY", "pk")
    monkeypatch.setattr(observability, "SECRET_KEY", "sk")
    sent = []
    monkeypatch.setattr(observability.urllib.request, "urlopen", lambda req, timeout: sent.append(req) or _Reply())
    monkeypatch.setattr(server, "MEMORY_DIR", str(tmp_path))
    monkeypatch.setattr(server, "classify", lambda m: {"intent": "tfm", "tools": [], "notify": False})
    monkeypatch.setattr(server, "retrieve", lambda *a, **k: [])
    monkeypatch.setattr(server, "call_bedrock", lambda c, m, b: ("Answer", {"inputTokens": 5, "outputTokens": 2}))

    TestClient(server.app).post("/chat", json={"message": "thesis?"}, headers=header)
    (request,) = sent
    assert request.full_url.endswith("/api/public/ingestion")
    assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"pk:sk").decode()
    batch = json.loads(request.data)["batch"]
    assert batch[0]["body"]["tags"] == [tag]
    assert batch[1]["body"]["usageDetails"] == {"input": 5, "output": 2}
