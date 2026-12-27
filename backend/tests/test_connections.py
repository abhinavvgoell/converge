import json
import os

import httpx
import pytest

from backend.main import app
from backend.tests.test_runs import wait

KEY = "fake-secret-12345"


def session(client, **kwargs):
    result = client.post(
        "/connections",
        json={"provider": "ollama", "model": "qwen2.5-coder:3b", **kwargs},
    )
    assert result.status_code == 200, result.text
    assert KEY not in result.text
    return {"X-Converge-Session": result.json()["session"]}


@pytest.mark.parametrize(
    "service,host",
    [
        ("openai", "api.openai.com"),
        ("anthropic", "api.anthropic.com"),
        ("gemini", "generativelanguage.googleapis.com"),
        ("deepseek", "api.deepseek.com"),
        ("ollama", "127.0.0.1"),
    ],
)
def test_connect(client, monkeypatch, service, host):
    def respond(req):
        assert req.url.host == host
        body = json.loads(req.content)
        assert KEY not in str(body)
        if service == "anthropic":
            assert (
                req.headers["x-api-key"] == KEY and "authorization" not in req.headers
            )
            return httpx.Response(
                200,
                json={
                    "stop_reason": "end_turn",
                    "content": [{"type": "text", "text": '{"ok":true}'}],
                },
            )
        if service == "ollama":
            assert "authorization" not in req.headers
            assert body["stream"] is False and body["format"] == "json"
            return httpx.Response(
                200, json={"done": True, "message": {"content": '{"ok":true}'}}
            )
        assert req.headers["authorization"] == "Bearer " + KEY
        assert (
            body.get("max_completion_tokens" if service == "openai" else "max_tokens")
            == 512
        )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": '{"ok":true}'}}]}
        )

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(respond), **kw),
    )
    headers = session(
        client,
        provider=service,
        model="test",
        api_key=KEY if service != "ollama" else "",
    )
    assert not any(m.get("session") for m in client.get("/models").json())
    result = client.get("/models", headers=headers)
    assert result.json()[-1]["provider"] == service and KEY not in result.text
    assert (
        client.post(f"/connections/{service}/remove", headers=headers).status_code
        == 200
    )
    assert not any(
        m.get("session") for m in client.get("/models", headers=headers).json()
    )
    assert KEY.encode() not in app.state.store.path.read_bytes()


def test_no_key_echo(client, monkeypatch):
    data = {"provider": "openai", "model": "test", "api_key": KEY}
    for bad in [
        {"model": ""},
        {"provider": "ollama"},
        {"base": "https://example.com"},
        {"auto": KEY},
    ]:
        result = client.post("/connections", json={**data, **bad})
        assert result.status_code == 422 and KEY not in result.text
    assert (
        client.post(
            "/connections", json=data, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )

    async def invalid(*args, **kwargs):
        return KEY, None

    monkeypatch.setattr("backend.adapters.Live.request", invalid)
    result = client.post("/connections", json=data)
    assert (
        result.status_code == 502
        and KEY not in result.text
        and not app.state.sessions.items
    )


def test_expiry_and_routing_consent(client, monkeypatch):
    async def probe(*args, **kwargs):
        return '{"ok":true}', None

    monkeypatch.setattr("backend.adapters.Live.request", probe)
    for prefix in ["HARNESS_", "HARNESS_MESSAGES_"]:
        monkeypatch.delenv(prefix + "MODEL", raising=False)
    headers = session(client)
    p = client.post(
        "/projects", json={"title": "test", "goal": "count", "template": "todo"}
    ).json()
    path = f"/projects/{p['id']}/runs"
    assert (
        client.post(path, json={"provider": "auto"}, headers=headers).status_code == 422
    )
    assert client.post(path, json={"provider": "ollama"}).status_code == 422
    app.state.sessions.items[headers["X-Converge-Session"]].expires = 0
    assert (
        client.post(path, json={"provider": "ollama"}, headers=headers).status_code
        == 422
    )


def test_auto_uses_only_opted_in_session_provider(client, monkeypatch):
    for prefix in ["HARNESS_", "HARNESS_MESSAGES_"]:
        monkeypatch.delenv(prefix + "MODEL", raising=False)

    async def respond(adapter, prompt, message, history, **kwargs):
        assert adapter.key == KEY and KEY not in prompt + message
        if "ok" in message:
            return '{"ok":true}', None
        return json.dumps({"expression": "1" if "Python" in prompt else "true"}), None

    async def verify(*args, **kwargs):
        pass

    monkeypatch.setattr("backend.adapters.Live.request", respond)
    monkeypatch.setattr("backend.agent.verify", verify)
    headers = session(client, provider="deepseek", model="test", api_key=KEY, auto=True)
    p = client.post(
        "/projects", json={"title": "Test", "goal": "Count", "template": "todo"}
    ).json()
    r = client.post(
        f"/projects/{p['id']}/runs", json={"provider": "auto"}, headers=headers
    ).raise_for_status()
    url = "/runs/" + r.json()["id"]
    run = wait(client, url, 30)
    assert run["status"] == "succeeded", run
    events = client.get(url + "/events").json()
    assert [
        e["data"]["provider"] for e in events if e["data"].get("type") == "dispatch"
    ] == ["deepseek", "deepseek"]
    assert KEY not in str(events) + str(run)
    assert KEY.encode() not in app.state.store.path.read_bytes()


@pytest.mark.skipif(
    os.getenv("TEST_OLLAMA") != "1", reason="Requires local Ollama and Docker browser"
)
def test_ollama_starter(client):
    headers = session(client, auto=True)
    p = client.post(
        "/projects",
        json={"title": "Tracker", "goal": "Count tasks", "template": "todo"},
    ).json()
    r = client.post(
        f"/projects/{p['id']}/runs",
        json={"provider": "ollama", "mode": "parallel"},
        headers=headers,
    ).raise_for_status()
    run = wait(client, "/runs/" + r.json()["id"], 190)
    assert run["status"] == "succeeded", run
