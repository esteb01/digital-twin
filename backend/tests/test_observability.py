import base64
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import observability
import server


def _payload(**overrides):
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
    return observability.build_payload(**args)


def _spans(payload):
    return payload["resourceSpans"][0]["scopeSpans"][0]["spans"]


def _attrs(span):
    out = {}
    for a in span["attributes"]:
        v = a["value"]
        out[a["key"]] = v.get("stringValue", v.get("intValue", [x.get("stringValue") for x in v.get("arrayValue", {}).get("values", [])]))
    return out


def test_root_span_and_generation():
    root, gen = _spans(_payload())
    assert gen["traceId"] == root["traceId"] and gen["parentSpanId"] == root["spanId"]
    assert len(root["traceId"]) == 32 and len(root["spanId"]) == 16
    r, g = _attrs(root), _attrs(gen)
    assert r["langfuse.trace.name"] == "chat"
    assert r["langfuse.session.id"] == "s1" and g["langfuse.session.id"] == "s1"
    assert r["langfuse.trace.tags"] == ["visitor"]
    assert r["langfuse.trace.metadata.latency_ms"] == "850"
    assert json.loads(r["langfuse.observation.input"]) == {"message": "thesis?"}
    assert g["langfuse.observation.type"] == "generation"
    assert json.loads(g["langfuse.observation.usage_details"]) == {"input": 120, "output": 30}
    assert int(root["endTimeUnixNano"]) - int(root["startTimeUnixNano"]) == 850_000_000


def test_no_generation_when_no_model_ran():
    assert [s["name"] for s in _spans(_payload(model=None))] == ["chat"]


def test_payload_holds_no_ip_or_headers():
    text = json.dumps(_payload()).lower()
    for word in ("client.address", "x-forwarded-for", "user_agent", "http.request.header"):
        assert word not in text


def test_disabled_without_keys(monkeypatch):
    monkeypatch.setattr(observability, "PUBLIC_KEY", "")
    monkeypatch.setattr(observability.urllib.request, "urlopen", lambda *a, **k: pytest.fail("must not send"))
    observability.record_turn(**dict(
        session_id="s", message="m", response="r", intent="other", sources=[], model=None,
        usage={}, started=datetime.now(), ended=datetime.now(), tags=[],
    ))


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (200, "{}", None),
        (200, '{"partialSuccess": {"rejectedSpans": 2, "errorMessage": "bad span"}}', "2 spans rejected: bad span"),
        (401, "", "HTTP 401 (check the keys"),
        (410, "gone", "HTTP 410: gone"),
    ],
)
def test_problem(status, body, expected):
    issue = observability.problem(status, body)
    assert issue is None if expected is None else issue.startswith(expected)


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


def test_quotes_around_keys_are_removed():
    assert observability.strip_quotes(' "pk-lf-123" ') == "pk-lf-123"


class _Reply:
    status = 200

    def read(self):
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize(
    "header,tag",
    [({}, "visitor"), ({"X-Twin-Eval": "tok"}, "eval"), ({"X-Twin-Eval": "forged"}, "visitor")],
)
def test_chat_sends_a_tagged_trace(monkeypatch, tmp_path, header, tag):
    import ratelimit

    monkeypatch.setattr(ratelimit, "EVAL_TOKEN", "tok")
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
    assert request.full_url.endswith("/api/public/otel/v1/traces")
    assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"pk:sk").decode()
    root, gen = _spans(json.loads(request.data))
    assert _attrs(root)["langfuse.trace.tags"] == [tag]
    assert json.loads(_attrs(gen)["langfuse.observation.usage_details"]) == {"input": 5, "output": 2}
