import asyncio
import hashlib
import io
import json
import sqlite3
import time
import zipfile
from copy import deepcopy

import pytest

from backend import verification as v
from backend.acceptance import evaluate
from backend.main import app
from backend.store import Conflict
from backend.tests.test_acceptance import (
    BAD,
    BROWSER,
    CASE,
    DATA,
    GOOD,
    MODEL,
    PAGE,
    PYTHON,
    SPEC,
)
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL
from backend.tests.test_workflows import CALC, CALC_API, CALC_PAGE, DOUBLE

CONFIG = {**APPROVAL, "repairs": 1}


def launch(client, monkeypatch, *, reply=None, options=CONFIG, files=BAD):
    async def respond(adapter, prompt, message, history, **kw):
        if not kw.get("source"):
            if kw.get("schema"):
                assert "current_source" not in message
                return json.dumps(DATA), {}
            return '{"ok":true}', {}
        data = json.loads(message)
        assert "scenario" not in data and "first" not in data and "second" not in data
        assert "37" not in message and "58" not in message
        assert data["target"] == "app.py" and data["role"] == "backend"
        return reply or "```python\n" + PYTHON + "```", {}

    monkeypatch.setattr("backend.adapters.Live.request", respond)
    headers = session(client)
    store = app.state.store
    idea = store.add_idea(
        {"brief": "Log observations and reject negative values", "plan": SPEC}
    )
    key = store.create_draft(idea["id"], {"status": "generating"})
    store.save_draft(key, {"status": "generated"}, files)
    path = "/drafts/" + key + "/verifications"
    response = client.post(path, headers=headers, json=options)
    return path, response, headers


def wait(client, path):
    deadline = time.monotonic() + 100
    while time.monotonic() < deadline:
        row = client.get(path).raise_for_status().json()[0]
        if row["status"] != "running":
            return row
        time.sleep(0.1)
    pytest.fail("verification pending")


def test_repair_and_archive(client, monkeypatch):
    seen = []

    async def verify(plan, files, scenario):
        seen.append((files, scenario))
        return 41 if files == BAD else 0

    monkeypatch.setattr(v, "evaluate", verify)
    path, response, headers = launch(client, monkeypatch)
    assert response.status_code == 202
    row = wait(client, path)
    assert row["status"] == "verified", row
    assert seen == [(BAD, CASE), (GOOD, CASE), (GOOD, CASE)]
    assert row["repairs"] == [{"task": "service", "role": "backend", "path": "app.py"}]
    assert [c["result"] for c in row["checks"]] == ["validation", "passed", "passed"]
    assert client.get(path.split("/verifications")[0]).json()["source"] == BAD
    url = path + "/" + row["id"] + "/source.zip"
    release = client.get(url).raise_for_status()
    assert hashlib.sha256(release.content).hexdigest() == row["sha256"]
    assert v.unpack(release.content, GOOD) == GOOD
    assert headers["X-Converge-Session"].encode() not in release.content
    assert (
        client.get(url.replace(path, "/drafts/other/verifications")).status_code == 404
    )
    with pytest.raises(Conflict):
        app.state.store.save_verification(row["id"], {"status": "failed"})
    with sqlite3.connect(app.state.store.path) as db:
        db.execute("UPDATE verifications SET archive=?", (b"changed",))
    assert client.get(url).status_code == 409


@pytest.mark.parametrize(
    "reply,limit,results",
    [
        (None, 0, [41]),
        (None, 1, [41, 0, 43]),
        (None, 1, [125]),
        (
            '{"tool":"create","path":"static/index.html","content":"wrong owner"}',
            1,
            [41],
        ),
        ('{"tool":"create","path":"checks.py","content":"pass"}', 1, [41]),
        ('{"tool":"command","command":"pass"}', 1, [41]),
    ],
)
def test_no_release(client, monkeypatch, reply, limit, results):
    async def verify(plan, files, scenario):
        return results.pop(0)

    monkeypatch.setattr(v, "evaluate", verify)
    path, response, _ = launch(
        client, monkeypatch, reply=reply, options={**CONFIG, "repairs": limit}
    )
    row = wait(client, path)
    assert row["status"] == "failed" and not results
    assert (
        client.get(path + "/" + response.json()["id"] + "/source.zip").status_code
        == 404
    )


def test_explicit_consent(client, monkeypatch):
    path, response, headers = launch(
        client, monkeypatch, options={**CONFIG, "approved": False}
    )
    assert response.status_code == 422
    for extra, code in [
        ({"approved": 1}, 422),
        ({"repairs": 3}, 422),
        ({"model": "changed"}, 409),
        ({"tests": []}, 422),
        ({"suite": "other"}, 422),
        ({"command": "run"}, 422),
    ]:
        assert (
            client.post(path, headers=headers, json={**CONFIG, **extra}).status_code
            == code
        )
    assert client.get(path).json() == []
    assert client.post(path, json=CONFIG).status_code == 422


def test_protected_state(client):
    store = app.state.store
    key = store.create_verification("draft", {"status": "running"})
    store.interrupt_verifications()
    assert store.verifications("draft")[0]["status"] == "interrupted"
    with pytest.raises(Conflict):
        store.save_verification(key, {"status": "verified"}, b"old")
    assert store.verification_archive("draft", key) is None


def test_frontend_assignment():
    spec = deepcopy(SPEC)
    spec["tasks"][1]["files"].append("app.js")
    assert v.target_for(v.Design.model_validate(spec), 44) == "app.js"
    assert v.target_for(MODEL, 45) == "static/index.html"
    assert v.target_for(MODEL, 41) == "app.py"
    assert v.target_for(MODEL, 125) is None


@BROWSER
def test_docker_repair_and_downloaded_zip(client, monkeypatch):
    path, response, _ = launch(client, monkeypatch)
    assert response.status_code == 202
    row = wait(client, path)
    assert row["status"] == "verified", row
    assert [c["result"] for c in row["checks"]] == ["validation", "passed", "passed"]
    url = path + "/" + row["id"] + "/source.zip"
    download = client.get(url).raise_for_status()
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert len(archive.namelist()) == 5
        files = {
            n[7:]: archive.read(n).decode()
            for n in archive.namelist()
            if n.startswith("source/")
        }
        assert files["static/index.html"] == PAGE and files["app.py"] == PYTHON
    assert asyncio.run(evaluate(MODEL, files, CASE)) == 0


@BROWSER
def test_plan_repair_and_archive(client, monkeypatch):
    async def respond(adapter, prompt, message, history, **kw):
        if kw.get("schema"):
            assert "current_source" not in message
            return json.dumps(DOUBLE), {}
        if kw.get("source"):
            data = json.loads(message)
            assert "scenario" not in data and "expect" not in data
            assert data["target"] == "app.py"
            assert "POST /double" in data["failure"]
            assert "requirement 1" in data["failure"]
            return json.dumps(
                {"tool": "create", "path": "app.py", "content": CALC_API}
            ), {}
        return '{"ok":true}', {}

    monkeypatch.setattr("backend.adapters.Live.request", respond)
    headers = session(client)
    store = app.state.store
    idea = store.add_idea({"brief": "Double a number", "plan": CALC.model_dump()})
    key = store.create_draft(idea["id"], {"status": "generating"})
    broken = {"app.py": CALC_API.replace("*2", "*3"), "static/index.html": CALC_PAGE}
    store.save_draft(key, {"status": "generated"}, broken)
    path = f"/drafts/{key}/verifications"
    response = client.post(path, headers=headers, json={**CONFIG, "suite": "auto"})
    assert response.status_code == 202
    row = wait(client, path)
    assert row["status"] == "verified", row
    assert row["suite"] == "plan-v1"
    assert row["scope"]["steps"][0]["fields"] == ["value"]
    assert row["scope"]["actions"] == ["fill", "click", "see"]
    assert [c["result"] for c in row["checks"]] == ["api", "passed", "passed"]
    release = client.get(path + "/" + row["id"] + "/source.zip").raise_for_status()
    assert (
        v.unpack(release.content, {**broken, "app.py": CALC_API})["app.py"] == CALC_API
    )
    assert client.get(f"/drafts/{key}").json()["source"] == broken
