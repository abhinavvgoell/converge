import json

import pytest

from backend import agent
from backend.context import search, source_context
from backend.reference import BLUEPRINTS, MARKERS
from backend.tests.test_runs import submit, wait


def test_symbol_rank_provenance_and_scope():
    files = {
        "index.html": "calculate_total()",
        "app.py": "\n" * 6 + "def calculate_total(rows):\n    return sum(rows)",
        "../secret": "def calculate_total(): pass",
    }
    first, second = search(files, 'calculate_total" OR NEAR ( *')
    assert (first.path, first.start, first.end) == ("app.py", 7, 8)
    assert first.text == "\n".join(files[first.path].splitlines()[6:8])
    assert second.path == "index.html"
    assert not search(files, "!!!")
    assert not search(files, "absent")


def test_budget_includes_headers_and_unicode():
    files = {"app.py": "def summary():\n    return 'आ' * 4"}
    events = []
    result = source_context(files, "summary", "retrieval", 768, events.append)
    size = len(result.encode())
    assert size == events[0]["source_bytes"] > len(result)
    assert source_context(files, "summary", "retrieval", size, events.append) == result
    assert source_context(files, "summary", "retrieval", size - 1, events.append) == ""
    assert events[-1]["ranges"] == []
    assert "return" not in json.dumps(events)
    with pytest.raises(ValueError):
        source_context({"app.py": "x" * 32768}, "x", "full", 768, events.append)


@pytest.mark.parametrize("template", BLUEPRINTS)
def test_reference_prompts(client, monkeypatch, template):
    monkeypatch.setenv("HARNESS_MODEL", "test-model")
    monkeypatch.setenv("HARNESS_BASE_URL", "http://localhost/v1")
    requests = []

    async def request(worker, prompt, message, history):
        role = "backend" if "Python" in prompt else "frontend"
        assert MARKERS[role] in message
        assert message.index(MARKERS[role]) < message.index(prompt)
        assert f"[{agent.OWNERS[role]} lines " in message
        assert "CREATE TABLE" not in message
        requests.append(role)
        return json.dumps({"expression": BLUEPRINTS[template].example(role)}), None

    async def verify(files, **kwargs):
        assert kwargs["template"] == template

    monkeypatch.setattr(agent.Live, "request", request)
    monkeypatch.setattr(agent, "verify", verify)
    project = client.post(
        "/projects", json={"title": "Tracker", "goal": "Search", "template": template}
    ).json()
    url = "/projects/" + project["id"] + "/runs"
    assert client.post(url, json={"retrieval_budget": 4097}).status_code == 422
    result = client.post(
        url, json={"provider": "live", "context_mode": "retrieval"}
    ).json()
    url = "/runs/" + result["id"]
    assert wait(client, url)["status"] == "succeeded"
    assert requests == ["backend", "frontend"]
    events = [
        e["data"]
        for e in client.get(url + "/events").json()
        if e["data"].get("type") == "context"
    ]
    assert len(events) == 2
    assert all(0 < event["source_bytes"] <= 768 for event in events)


def test_tool_loop_refreshes_index(client, monkeypatch):
    monkeypatch.setenv("HARNESS_MODEL", "test-model")
    monkeypatch.setenv("HARNESS_BASE_URL", "http://localhost/v1")

    async def request(worker, prompt, message, history):
        if not history:
            return json.dumps(
                {
                    "tool": "append_file",
                    "path": "app.py",
                    "content": "\n# heading revision_2\n",
                    "final": False,
                }
            ), None
        assert "revision_2" in message
        return json.dumps(
            {
                "tool": "append_file",
                "path": "app.py",
                "content": "\n# done\n",
                "final": True,
            }
        ), None

    async def check(files):
        assert "# done" in files["app.py"]

    monkeypatch.setattr(agent.Live, "request", request)
    monkeypatch.setattr(agent, "verify", check)
    url = submit(
        client, provider="live", context_mode="retrieval", retrieval_budget=4096
    )
    assert wait(client, url)["status"] == "succeeded"
