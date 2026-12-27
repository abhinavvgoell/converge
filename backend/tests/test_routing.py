import json
import os

import pytest

from backend import agent
from backend.reference import BLUEPRINTS
from backend.routing import NoRoute, Router
from backend.tests.test_runs import wait


def configure(monkeypatch, primary, secondary):
    for prefix, name, profile in [
        ("HARNESS_", "primary", primary),
        ("HARNESS_MESSAGES_", "secondary", secondary),
    ]:
        monkeypatch.setenv(prefix + "MODEL", name)
        monkeypatch.setenv(prefix + "BASE_URL", "http://127.0.0.1/v1")
        monkeypatch.setenv(prefix + "PROFILE", json.dumps(profile))


def test_eligibility_and_ties(monkeypatch):
    cheap = {"input_rate": 1, "output_rate": 1}
    configure(monkeypatch, {**cheap, "latency_ms": 30}, {**cheap, "latency_ms": 10})

    def choose(cap=None):
        return Router().select("backend", "a", "b", [], cap)[0].model

    assert choose() == "secondary"
    configure(monkeypatch, cheap, cheap)
    assert choose() == "primary"
    configure(monkeypatch, cheap, {"strengths": {"backend": 90}})
    assert choose() == "secondary"
    assert choose(3) == "primary"
    configure(monkeypatch, {"input_rate": 20, "output_rate": 10}, cheap)
    assert choose() == "secondary"
    configure(monkeypatch, {"context_tokens": 2100}, {"tools": False})
    with pytest.raises(NoRoute, match="context too small"):
        choose()


def submit_auto(client, **options):
    project = client.post(
        "/projects", json={"title": "Tasks", "goal": "Count", "template": "todo"}
    ).json()
    res = client.post(
        f"/projects/{project['id']}/runs", json={"provider": "auto", **options}
    )
    return "/runs/" + res.raise_for_status().json()["id"]


def dispatches(client, url):
    return [
        e["data"]
        for e in client.get(url + "/events").json()
        if e["data"].get("type") == "dispatch"
    ]


async def reply(self, prompt, message, history):
    role = "backend" if "Python" in prompt else "frontend"
    return json.dumps({"expression": BLUEPRINTS["todo"].example(role)}), None


def test_auto_routes_repairs_and_logs_models(client, monkeypatch):
    configure(
        monkeypatch,
        {"strengths": {"backend": 95}},
        {"strengths": {"frontend": 95, "repair": 90}},
    )
    monkeypatch.setattr(agent.Live, "request", reply)
    checks = []

    async def check(files, **kwargs):
        checks.append(files)
        if len(checks) == 1:
            raise agent.CheckFailed(19)

    monkeypatch.setattr(agent, "verify", check)
    url = submit_auto(client, mode="parallel")
    result = wait(client, url, 30)
    assert result["status"] == "succeeded", result
    assert result["latest"]["model"] == "live/primary, messages/secondary"
    assert {d["tag"]: d["provider"] for d in dispatches(client, url)} == {
        "backend": "live",
        "frontend": "messages",
        "repair": "messages",
    }
    assert client.get(url + "/usage").json()["reserved_microusd"] is None


def test_shared_reservations_survive_resume(client, monkeypatch):
    configure(monkeypatch, {"input_rate": 1, "output_rate": 1}, {"enabled": False})
    monkeypatch.setattr(agent.Live, "request", reply)
    url = submit_auto(client, max_cost_microusd=3, mode="parallel")
    for attempt in range(2):
        if attempt:
            assert client.post(url + "/resume").status_code == 202
        run = wait(client, url, 30)
        assert run["status"] == "interrupted"
        assert "exceeds budget" in run["latest"]["error"]
        assert len(dispatches(client, url)) == 1
        assert client.get(url + "/usage").json()["reserved_microusd"] == 3


@pytest.mark.skipif(
    os.getenv("TEST_ROUTING") != "1",
    reason="Opt in to both providers with Docker and Chromium",
)
def test_dual_protocol_smoke(client, monkeypatch):
    monkeypatch.setenv("HARNESS_PROFILE", '{"strengths":{"backend":95}}')
    monkeypatch.setenv("HARNESS_MESSAGES_PROFILE", '{"strengths":{"frontend":95}}')
    url = submit_auto(client, mode="parallel")
    result = wait(client, url, 190)
    assert result["status"] == "succeeded", result["latest"]
    assert {d["provider"] for d in dispatches(client, url)} == {"live", "messages"}
