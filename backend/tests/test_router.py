import router


def _reply(text):
    return {"output": {"message": {"content": [{"text": text}]}}}


def test_classify_parses_json(monkeypatch):
    monkeypatch.setattr(router._bedrock, "converse", lambda **_: _reply('ok {"intent": "tfm", "tools": [], "notify": false}'))
    assert router.classify("tell me about your thesis") == {"intent": "tfm", "tools": [], "notify": False}


def test_classify_drops_unknown_intent_and_tools(monkeypatch):
    monkeypatch.setattr(
        router._bedrock,
        "converse",
        lambda **_: _reply('{"intent": "hack", "tools": ["rm_rf", "search_github", "search_github"]}'),
    )
    result = router.classify("hi")
    assert result["intent"] == "other"
    assert result["tools"] == ["search_github"]


def test_classify_falls_back_on_garbage(monkeypatch):
    monkeypatch.setattr(router._bedrock, "converse", lambda **_: _reply("no json here"))
    assert router.classify("hi") == {"intent": "other", "tools": [], "notify": False}


def test_notify_hint_adds_notify_owner(monkeypatch):
    monkeypatch.setattr(router._bedrock, "converse", lambda **_: _reply('{"intent": "other", "tools": []}'))
    result = router.classify("Please tell Esteban to call me")
    assert result["notify"] is True
    assert "notify_owner" in result["tools"]


def test_source_type_for_intent():
    assert router.source_type_for_intent("tfm") == "tfm"
    assert router.source_type_for_intent("other") is None
