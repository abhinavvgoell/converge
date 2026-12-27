import io
import json
import os
import subprocess
import time
import zipfile
from threading import Event
from uuid import uuid4

import pytest

from backend import agent, sandbox
from backend.agent import starter
from backend.sandbox import CheckFailed, run_checks
from backend.tests.test_runs import submit, wait

docker = pytest.mark.skipif(os.getenv("TEST_DOCKER") != "1", reason="Set TEST_DOCKER=1")


@docker
@pytest.mark.parametrize(
    ("expression", "owner"), [("True", "backend"), ("len(items())", "frontend")]
)
def test_summary_contract(expression, owner):
    files = starter()
    files["app.py"] += (
        "\n@app.get('/summary')\ndef summary():\n    return {'total': "
        + expression
        + "}\n"
    )
    with pytest.raises(CheckFailed) as error:
        run_checks(files, summary=True)
    assert error.value.owner == owner
    assert "F08" in error.value.evidence()["requirements"]


def test_infrastructure_has_no_coding_owner():
    assert CheckFailed(125).owner is None


@pytest.mark.skipif(
    os.getenv("TEST_LIVE_REPAIR") != "1", reason="Opt in to live repair"
)
def test_live_summary_repair(client, monkeypatch):
    # Hold the initial defect constant across model versions. Only repair uses live inference.
    async def broken_build(*args):
        files = agent.parallel_starter()
        files["app.py"] += (
            "\n@app.get('/summary')\ndef summary():\n    return {'total': 99}\n"
        )
        files["index.html"] = files["index.html"].replace(
            "<h1>Tasks</h1>", "<h1>Study</h1><output id='total'></output>"
        )
        return files

    monkeypatch.setattr(agent, "parallel", broken_build)
    project = client.post(
        "/projects", json={"title": "Study", "goal": "Show task count"}
    ).json()
    response = client.post(
        f"/projects/{project['id']}/runs", json={"provider": "live", "mode": "parallel"}
    )
    url = "/runs/" + response.json()["id"]
    result = wait(client, url, 190)
    events = [e["data"] for e in client.get(url + "/events").json()]
    print(
        [
            e
            for e in events
            if e.get("type") in ("check_failed", "repair", "verified", "model")
        ]
    )
    assert result["status"] == "succeeded", result
    assert events[-2]["repairs"] == 1
    assert any(e.get("type") == "model" and e.get("owner") == "backend" for e in events)


@docker
def test_cancel_running_container(client, monkeypatch):
    token = uuid4()
    monkeypatch.setattr(sandbox, "uuid4", lambda: token)

    def containers():
        return subprocess.check_output(
            [
                "docker",
                "ps",
                "-a",
                "--filter",
                f"name=harness-{token.hex}",
                "--format",
                "{{.Names}}",
            ],
            timeout=10,
        ).strip()

    async def hang(*args):
        return json.dumps(
            {
                "tool": "write_file",
                "path": "app.py",
                "content": "while True: pass",
                "final": True,
            }
        ), None

    monkeypatch.setattr(agent.Offline, "complete", hang)
    url = submit(client)
    deadline = time.monotonic() + 12
    while not containers():
        assert time.monotonic() < deadline
        time.sleep(0.1)
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert not containers()
    assert client.get(url + "/artifacts/source.zip").status_code == 409


def test_cancel_before_merge(client, monkeypatch):
    started = Event()
    drained = Event()

    def integrating(self, patches, stop):
        started.set()
        if stop.wait(10):
            drained.set()
        return {}

    monkeypatch.setattr(agent.Workspace, "integrate", integrating)
    url = submit(client, mode="parallel")
    assert started.wait(30)
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert drained.is_set()
    events = client.get(url + "/events").json()
    assert all(e["data"].get("type") != "merged" for e in events)
    assert events[-1]["status"] == "cancelled"


@docker
def test_recover_real_mismatch(client, monkeypatch):
    original = agent.Offline.complete
    calls = []

    async def inject(worker, spec, history):
        reply, usage = await original(worker, spec, history)
        if worker.role == "backend" and worker.role not in calls:
            reply = reply.replace("len(items())", "99")
        calls.append(worker.role)
        return reply, usage

    monkeypatch.setattr(agent.Offline, "complete", inject)
    url = submit(client, mode="parallel")
    result = wait(client, url, 90)
    assert result["status"] == "succeeded", result
    assert calls.count("backend") == 2 and calls.count("frontend") == 1
    events = [event["data"] for event in client.get(url + "/events").json()]
    failure = next(event for event in events if event.get("type") == "check_failed")
    assert failure["exit_code"] == 16 and failure["owner"] == "backend"
    assert events[-2]["repairs"] == 1
    with zipfile.ZipFile(
        io.BytesIO(client.get(url + "/artifacts/source.zip").content)
    ) as archive:
        assert b"len(items())" in archive.read("app.py")


@pytest.mark.parametrize(("limit", "attempts"), [(0, 0), (1, 1), (4, 2)])
def test_repeated_failure(client, monkeypatch, limit, attempts):
    async def fail(files):
        raise CheckFailed(17)

    monkeypatch.setattr(agent, "verify", fail)
    url = submit(client, max_repairs=limit)
    assert wait(client, url)["status"] == "failed"
    events = client.get(url + "/events").json()
    assert sum(event["data"].get("type") == "repair" for event in events) == attempts
    assert client.get(url + "/artifacts/source.zip").status_code == 409


def test_budget_stops_before_dispatch(client):
    url = submit(client, max_calls=1)
    assert wait(client, url)["latest"]["error"] == "Run call budget exhausted"
    assert (
        sum(
            e["data"].get("type") == "dispatch"
            for e in client.get(url + "/events").json()
        )
        == 1
    )


def test_live_repair_scope_and_usage(client, monkeypatch):
    monkeypatch.setenv("HARNESS_MODEL", "test-double")
    monkeypatch.setenv("HARNESS_BASE_URL", "http://localhost/v1")

    async def complete(worker, spec, history):
        if "Repair only app.py" in spec.goal:
            assert "summary endpoint" in spec.goal
        return json.dumps(
            {
                "tool": "append_file",
                "path": "index.html",
                "content": "bad",
                "final": True,
            }
        ), {"prompt_tokens": 23}

    async def fail(files):
        raise CheckFailed(16)

    monkeypatch.setattr(agent.Live, "complete", complete)
    monkeypatch.setattr(agent, "verify", fail)
    url = submit(client, provider="live")
    assert wait(client, url)["latest"]["error"] == "Write outside task ownership"
    calls = [
        event["data"]
        for event in client.get(url + "/events").json()
        if event["data"].get("type") == "model"
    ]
    assert len(calls) == 2 and calls[-1]["usage"] == {"prompt_tokens": 23}
    assert calls[-1]["estimated_tokens"] > 0
    usage = client.get(url + "/usage").json()
    assert usage["reported"]["prompt_tokens"] == 46
    assert usage["reported"]["completion_tokens"] is None
    assert usage["billed_usd"] is None
    assert usage["dispatched"] == 2 and usage["repairs"] == 1
