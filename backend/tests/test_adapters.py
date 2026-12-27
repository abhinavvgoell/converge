import asyncio
import json
import os

import httpx
import pytest

from backend.adapters import Messages, RunError
from backend.tests.test_runs import wait


def test_capabilities_no_secrets(client, monkeypatch):
    monkeypatch.setenv("HARNESS_MESSAGES_MODEL", "secondary")
    monkeypatch.setenv("HARNESS_MESSAGES_BASE_URL", "https://secondary.example/v1")
    monkeypatch.setenv("HARNESS_MESSAGES_API_KEY", "secret-value")
    result = client.get("/models")
    assert "secret-value" not in result.text and "secondary.example" not in result.text
    assert result.json()[1]["configured"]
    project = client.post("/projects", json={"title": "Code", "goal": "Count"}).json()
    for profile in ('{"tools":false}', '{"enabled":false}', '{"secret-value":0}'):
        monkeypatch.setenv("HARNESS_MESSAGES_PROFILE", profile)
        result = client.post(
            f"/projects/{project['id']}/runs", json={"provider": "messages"}
        )
        assert result.status_code == 422 and "secret-value" not in result.text
    monkeypatch.setenv("HARNESS_MESSAGES_BASE_URL", "http://secondary.example/v1")
    with pytest.raises(RunError):
        Messages()


def test_messages_transport(monkeypatch):
    monkeypatch.setenv("HARNESS_MESSAGES_MODEL", "secondary")
    monkeypatch.setenv("HARNESS_MESSAGES_BASE_URL", "https://secondary.example/v1")
    monkeypatch.setenv("HARNESS_MESSAGES_API_KEY", "messages-key")
    monkeypatch.setenv("HARNESS_API_KEY", "unrelated")
    responses = [
        {
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "{}"}],
            "usage": {"input_tokens": 12, "output_tokens": 4},
        },
        {"stop_reason": "max_tokens", "content": []},
        {"stop_reason": "end_turn", "content": [{"type": "tool_use"}]},
    ]

    def respond(request):
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "messages-key"
        assert "authorization" not in request.headers
        data = json.loads(request.content)
        assert data["system"] == "instructions"
        assert data["messages"] == [{"role": "user", "content": "task"}]
        return httpx.Response(200, json=responses.pop(0))

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs),
    )
    adapter = Messages()
    assert asyncio.run(adapter.request("instructions", "task", [])) == (
        "{}",
        {"prompt_tokens": 12, "completion_tokens": 4},
    )
    for _ in range(2):
        with pytest.raises(RunError):
            asyncio.run(adapter.request("instructions", "task", []))


@pytest.mark.skipif(
    os.getenv("TEST_MESSAGES") != "1", reason="Opt in to Messages and Chromium"
)
def test_messages_reference_build(client):
    project = client.post(
        "/projects", json={"title": "Tasks", "goal": "Count", "template": "todo"}
    ).json()
    result = client.post(
        f"/projects/{project['id']}/runs",
        json={"provider": "messages", "mode": "parallel"},
    ).raise_for_status()
    url = "/runs/" + result.json()["id"]
    run = wait(client, url, 190)
    assert run["status"] == "succeeded", run
    assert client.get(url + "/usage").json()["reported"]["prompt_tokens"] > 0
