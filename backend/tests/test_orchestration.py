import asyncio
import json
import os
import sqlite3
import time
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend.adapters import RunError
from backend.main import app
from backend.orchestration import Approval, Contribution, Schedule
from backend.source_tree import FILE_LIMIT
from backend.tests.test_connections import KEY, session
from backend.tests.test_drafts import APPROVAL, wait_for
from backend.tests.test_ideas import PLAN

PARALLEL = {**APPROVAL, "mode": "parallel"}
FRONTEND = {"provider": "openai", "model": "test-model"}


def design():
    plan = deepcopy(PLAN)
    plan["tasks"][1]["depends_on"] = []
    plan["tasks"].append(
        {
            "id": "join",
            "role": "integration",
            "description": "Connect both components",
            "files": ["main.js"],
            "depends_on": ["service", "screen"],
        }
    )
    return plan


def save(plan=None):
    idea = app.state.store.add_idea(
        {"brief": "Book a pottery class", "plan": plan or design()}
    )
    return "/ideas/" + idea["id"] + "/drafts"


def mock(monkeypatch, respond):
    async def request(adapter, prompt, message, history, **kwargs):
        if not kwargs.get("source"):
            return '{"ok":true}', None
        assert KEY not in message
        return await respond(adapter.name, json.loads(message)), None

    monkeypatch.setattr("backend.adapters.Live.request", request)


def start(client, headers, options=PARALLEL, plan=None):
    response = client.post(save(plan), headers=headers, json=options)
    assert response.status_code == 202, response.text
    return response.json()["id"]


def poll(client, key, ready):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        draft = client.get("/drafts/" + key).json()
        if ready(draft):
            return draft
        time.sleep(0.02)
    pytest.fail(str(draft))


def mixed_start(client, plan=None):
    headers = session(client)
    client.post(
        "/connections", json={**FRONTEND, "api_key": KEY}, headers=headers
    ).raise_for_status()
    options = {**PARALLEL, "roles": {"frontend": FRONTEND}}
    return start(client, headers, options, plan), headers, options


def test_waves_and_manual_routing(client, monkeypatch):
    rendezvous = asyncio.Event()
    calls = {}

    async def respond(provider, ctx):
        calls[ctx["task"]] = (provider, ctx)
        if ctx["task"] != "join":
            if len(calls) == 2:
                rendezvous.set()
            await asyncio.wait_for(rendezvous.wait(), 3)
        return "```\n" + ctx["task"] + "\n```"

    mock(monkeypatch, respond)
    key, headers, options = mixed_start(client)
    result = wait_for(client, key)
    assert result["status"] == "generated" and result["calls"] == 3
    assert [w["wave"] for w in result["workers"]] == [1, 1, 2]
    assert calls["screen"][0] == "openai"
    assert calls["service"][0] == calls["join"][0] == "ollama"
    assert (
        calls["service"][1]["previous_excerpts"]
        == calls["screen"][1]["previous_excerpts"]
        == {}
    )
    assert calls["join"][1]["previous_excerpts"] == {
        "app.py": "service\n",
        "static/index.html": "screen\n",
    }
    assert {c[1]["contract"]["revision"] for c in calls.values()} == {
        result["contract"]
    }
    assert app.state.store.draft_snapshot(key) is None
    assert KEY.encode() not in app.state.store.path.read_bytes()
    assert (
        client.post(
            "/drafts/" + key + "/resume", headers=headers, json=options
        ).status_code
        == 409
    )


def test_role_consent(client, monkeypatch):
    mock(monkeypatch, None)
    headers = session(client)
    path = save()
    for roles, expected in [
        ({"other": FRONTEND}, 422),
        ({"frontend": FRONTEND}, 422),
        ({"frontend": {"provider": "ollama", "model": "other"}}, 409),
        ({"database": {"provider": "ollama", "model": APPROVAL["model"]}}, 422),
    ]:
        assert (
            client.post(
                path, headers=headers, json={**PARALLEL, "roles": roles}
            ).status_code
            == expected
        )
    assert client.get(path).json() == []


def test_conflicts_and_combined_limit():
    plan = design()
    plan["tasks"][0]["files"] += ["data.py", "schema.sql"]
    plan["tasks"][1]["files"] += ["style.css"]
    schedule = Schedule(
        {"id": "id", "brief": "Book a seat", "plan": plan}, Approval(**PARALLEL), {}
    )
    task, other = schedule.batches[0]
    _, base = schedule.base(schedule.batches[0])
    result = Contribution(
        task=task.id, base=base, files={p: "x" * FILE_LIMIT for p in task.files}
    )
    for changes in [
        {"task": other.id},
        {"base": "stale"},
        {"files": {"app.py": "x"}},
        {"files": {**result.files, "style.css": "x"}},
    ]:
        with pytest.raises(RunError, match="Conflicting"):
            schedule.merge(task, base, result.model_copy(update=changes))
        assert not schedule.files
    schedule.merge(task, base, result)
    with pytest.raises(RunError, match="Conflicting"):
        schedule.merge(task, base, result)
    with pytest.raises(RunError, match="size limit"):
        schedule.merge(
            other,
            base,
            Contribution(
                task=other.id,
                base=base,
                files={p: "y" * FILE_LIMIT for p in other.files},
            ),
        )
    assert schedule.files == result.files


@pytest.mark.parametrize("fail", [False, True])
def test_stop_siblings(client, monkeypatch, fail):
    stopped = set()
    started = asyncio.Event()

    async def respond(_, ctx):
        assert ctx["task"] != "join"
        if ctx["task"] == "service" and fail:
            await started.wait()
            return '{"tool":"create","path":"main.js","content":"wrong owner"}'
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            stopped.add(ctx["task"])

    mock(monkeypatch, respond)
    key, _, _ = mixed_start(client)
    if fail:
        result = wait_for(client, key)
        assert result["status"] == "failed" and stopped == {"screen"}
    else:
        state = poll(client, key, lambda d: len(d["active"]) == 2)
        assert set(state["active"]) == {"screen", "service"}
        result = client.post("/drafts/" + key + "/cancel").json()
        assert result["status"] == "cancelled" and stopped == {"screen", "service"}
    assert result["source"] is None and result["calls"] == 2
    assert app.state.store.draft_snapshot(key) is None


def test_two_slots_share_one_call_budget(client, monkeypatch):
    calls = []

    async def respond(_, ctx):
        calls.append(ctx["task"])
        await asyncio.sleep(0)
        return '{"tool":"list"}'

    mock(monkeypatch, respond)
    plan = design()
    plan["tasks"][2]["depends_on"] = []
    key, _, _ = mixed_start(client, plan)
    result = wait_for(client, key)
    assert [w["wave"] for w in result["workers"]] == [1, 1, 2]
    assert result["calls"] == result["limit"] == len(calls) == 7
    assert set(calls) == {"screen", "service"}
    assert result["status"] == "failed" and "budget" in result["error"]
    assert app.state.store.draft_snapshot(key) is None


def test_restart_mid_wave(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    calls = []

    async def respond(_, ctx):
        calls.append(ctx["task"])
        if ctx["task"] == "screen":
            assert ctx["previous_excerpts"] == {}
            if calls.count("screen") == 1:
                await asyncio.sleep(60)
        return "```\n" + ctx["task"] + "\n```"

    mock(monkeypatch, respond)
    with TestClient(app) as client:
        key = start(client, session(client))
        url = "/drafts/" + key
        partial = poll(
            client, key, lambda d: d["completed"] == ["app.py"] and d["calls"] == 2
        )
        assert partial["source"] is None and "service\n" not in str(partial)
    with TestClient(app) as client:
        row = client.get(url).json()
        assert (
            row["status"] == "interrupted"
            and not row["active"]
            and row["source"] is None
        )
        assert client.post(url + "/resume", json=PARALLEL).status_code == 422
        headers = session(client)
        assert (
            client.post(url + "/resume", headers=headers, json=APPROVAL).status_code
            == 409
        )
        store = app.state.store
        original = store.idea(row["idea_id"])
        changed = {**original, "brief": "A different brief"}
        with sqlite3.connect(store.path) as db:
            db.execute("UPDATE ideas SET snapshot=?", (json.dumps(changed),))
        assert (
            client.post(url + "/resume", headers=headers, json=PARALLEL).status_code
            == 409
        )
        with sqlite3.connect(store.path) as db:
            db.execute("UPDATE ideas SET snapshot=?", (json.dumps(original),))
        contents, _ = store.draft_snapshot(key)
        with sqlite3.connect(store.path) as db:
            db.execute("UPDATE draft_snapshots SET contents='{}'")
        assert (
            client.post(url + "/resume", headers=headers, json=PARALLEL).status_code
            == 409
        )
        with sqlite3.connect(store.path) as db:
            db.execute("UPDATE draft_snapshots SET contents=?", (contents,))
        assert (
            client.post(url + "/resume", headers=headers, json=PARALLEL).status_code
            == 202
        )
        result = wait_for(client, key)
        assert result["status"] == "generated" and result["calls"] == 4
        assert result["resumes"] == 1 and result["source"]["app.py"] == "service\n"
        assert (
            calls.count("service") == 1
            and calls.count("screen") == 2
            and calls[-1] == "join"
        )
        assert store.draft_snapshot(key) is None


@pytest.mark.skipif(
    os.getenv("TEST_PARALLEL_DRAFT") != "1", reason="Opt into local parallel generation"
)
def test_live_parallel(client):
    plan = design()
    plan["tasks"].pop()
    plan["tasks"][0]["description"] = (
        "Serve the HTML and GET /sessions as a list of {id,capacity} objects."
    )
    plan["tasks"][1]["description"] = (
        "Use one small HTML file with inline JS to display GET /sessions objects with id and capacity."
    )
    key = start(client, session(client), plan=plan)
    result = wait_for(client, key, 1210)
    assert result["status"] == "generated", result.get("error")
    assert [w["wave"] for w in result["workers"]] == [1, 1]
    assert "FastAPI" in result["source"]["app.py"]
    assert "<html" in result["source"]["static/index.html"].lower()


@pytest.mark.parametrize("outcome", ["finish", "cancel", "fail"])
def test_shared_local_port_queues_before_reservation(client, monkeypatch, outcome):
    calls = []
    release = asyncio.Event()

    async def respond(_, ctx):
        calls.append(ctx["task"])
        if ctx["task"] == "service":
            await asyncio.wait_for(release.wait(), 5)
            if outcome == "fail":
                raise RunError("Service failed")
        if ctx["task"] == "screen":
            assert ctx["previous_excerpts"] == {}
        return "```\n" + ctx["task"] + "\n```"

    mock(monkeypatch, respond)
    key = start(client, session(client))
    state = poll(client, key, lambda d: d["calls"] > 0)
    assert state["active"] == {"service": "app.py"}
    assert state["calls"] == 1 and calls == ["service"]
    assert [w["wave"] for w in state["workers"]] == [1, 1, 2]
    if outcome == "cancel":
        result = client.post("/drafts/" + key + "/cancel").raise_for_status().json()
    else:
        client.portal.call(release.set)
        result = wait_for(client, key)
    if outcome == "finish":
        assert result["status"] == "generated"
        assert calls == ["service", "screen", "join"]
    else:
        assert result["status"] == ("cancelled" if outcome == "cancel" else "failed")
        assert calls == ["service"] and result["source"] is None
    assert not result["active"] and result["calls"] == len(calls)
    assert app.state.store.draft_snapshot(key) is None


@pytest.mark.parametrize("port", [11434, 18876])
def test_loopback_aliases_and_other_ports(client, monkeypatch, port):
    monkeypatch.setenv("HARNESS_MODEL", "local-alias")
    monkeypatch.setenv("HARNESS_BASE_URL", f"http://localhost:{port}/v1")
    monkeypatch.delenv("HARNESS_API_KEY", raising=False)
    rendezvous = asyncio.Event()
    active = set()
    overlap = False

    async def respond(provider, ctx):
        nonlocal overlap
        active.add(provider)
        if len(active) == 2:
            overlap = True
            rendezvous.set()
        if port == 18876:
            await asyncio.wait_for(rendezvous.wait(), 3)
        else:
            await asyncio.sleep(0)
        active.remove(provider)
        return "```\n" + ctx["task"] + "\n```"

    mock(monkeypatch, respond)
    options = {
        **PARALLEL,
        "roles": {"frontend": {"provider": "live", "model": "local-alias"}},
    }
    key = start(client, session(client), options)
    result = wait_for(client, key)
    assert result["status"] == "generated"
    assert overlap == (port == 18876)
