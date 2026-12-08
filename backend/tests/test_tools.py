import tools


def test_extract_contact_email_and_linkedin():
    text = "write me at jane.doe@example.com or linkedin.com/in/jane-doe"
    assert tools.extract_visitor_contact(text) == "jane.doe@example.com linkedin.com/in/jane-doe"


def test_extract_contact_none():
    assert tools.extract_visitor_contact("no contact here") is None


def test_notify_owner_without_webhook_gives_fallback(monkeypatch):
    monkeypatch.setattr(tools, "DISCORD_WEBHOOK_URL", "")
    assert "not configured" in tools.notify_owner("hello")


def test_run_tools_dispatches(monkeypatch):
    monkeypatch.setattr(tools, "search_github", lambda q: f"search:{q}")
    monkeypatch.setattr(tools, "get_latest_commit_activity", lambda: "commits")
    out = tools.run_tools(["search_github", "get_latest_commit_activity", "unknown"], "terraform")
    assert out == "search:terraform\n\ncommits"


def test_briefing_empty_without_messages():
    assert tools.summarize_visitor_session(["  ", ""]) == ""
