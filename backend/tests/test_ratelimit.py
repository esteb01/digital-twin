import io
from datetime import datetime, timezone

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

import ratelimit
import server


class FakeS3:
    def __init__(self):
        self.objects = {}

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body):
        self.objects[Key] = Body


@pytest.fixture
def limiter(monkeypatch):
    s3 = FakeS3()
    monkeypatch.setattr(ratelimit, "ENABLED", True)
    monkeypatch.setattr(ratelimit, "SALT", "salt")
    monkeypatch.setattr(ratelimit, "BUCKET", "bucket")
    monkeypatch.setattr(ratelimit, "MAX_PER_HOUR", 3)
    monkeypatch.setattr(ratelimit, "_s3", s3)
    return s3


NOW = datetime(2026, 12, 8, 21, 15, tzinfo=timezone.utc)


def test_allows_up_to_the_limit_then_blocks(limiter):
    assert [ratelimit.allow("1.2.3.4", NOW) for _ in range(4)] == [True, True, True, False]
    assert ratelimit.allow("5.6.7.8", NOW) is True


def test_new_hour_resets(limiter):
    for _ in range(3):
        ratelimit.allow("1.2.3.4", NOW)
    assert ratelimit.allow("1.2.3.4", NOW.replace(hour=22)) is True


def test_ip_is_never_stored(limiter):
    ratelimit.allow("1.2.3.4", NOW)
    (key,) = limiter.objects
    assert "1.2.3.4" not in key and key.startswith("ratelimit/2026120821/")


def test_off_without_salt(monkeypatch):
    monkeypatch.setattr(ratelimit, "ENABLED", False)
    assert all(ratelimit.allow("1.2.3.4") for _ in range(100))


def test_eval_needs_the_token(monkeypatch):
    monkeypatch.setattr(ratelimit, "EVAL_TOKEN", "tok")
    assert ratelimit.is_eval("tok") and not ratelimit.is_eval("1") and not ratelimit.is_eval(None)
    monkeypatch.setattr(ratelimit, "EVAL_TOKEN", "")
    assert not ratelimit.is_eval("")


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MEMORY_DIR", str(tmp_path))
    monkeypatch.setattr(server, "classify", lambda m: {"intent": "tfm", "tools": [], "notify": False})
    monkeypatch.setattr(server, "retrieve", lambda *a, **k: [])
    monkeypatch.setattr(server, "call_bedrock", lambda c, m, b: ("Answer", {}))
    return TestClient(server.app)


def test_chat_blocks_after_the_limit(limiter, client):
    headers = {"X-Forwarded-For": "9.9.9.9, 10.0.0.1"}
    replies = [client.post("/chat", json={"message": "thesis?"}, headers=headers).json() for _ in range(4)]
    assert [r["intent"] for r in replies] == ["tfm", "tfm", "tfm", "rate_limited"]
    assert replies[-1]["response"] == ratelimit.LIMIT_EN
    spanish = client.post("/chat", json={"message": "¿De qué trata tu TFM?"}, headers=headers).json()
    assert spanish["response"] == ratelimit.LIMIT_ES


def test_eval_traffic_skips_the_limit(limiter, client, monkeypatch):
    monkeypatch.setattr(ratelimit, "EVAL_TOKEN", "tok")
    headers = {"X-Forwarded-For": "9.9.9.9", "X-Twin-Eval": "tok"}
    intents = {client.post("/chat", json={"message": "thesis?"}, headers=headers).json()["intent"] for _ in range(6)}
    assert intents == {"tfm"}


def test_long_message_is_refused_without_the_model(client, monkeypatch):
    monkeypatch.setattr(server, "call_bedrock", lambda *a: pytest.fail("model must not run"))
    body = client.post("/chat", json={"message": "x" * 501}).json()
    assert body["intent"] == "too_long" and body["response"] == ratelimit.TOO_LONG_EN
