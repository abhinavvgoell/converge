import asyncio
import hashlib
import json
import os
import sqlite3

import pytest

from backend import verification
from backend.main import app
from backend.tests.test_acceptance import BROWSER, CASE, GOOD, MODEL, PAGE, SPEC
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL
from backend.tests.test_verification import wait

TARGET = "static/index.html"
EDITED = PAGE.replace(
    "<form>",
    "<button onclick=\"document.querySelector('form').reset()\">Clear form</button><form>",
)


def seed(store, files=GOOD, *, saved=True):
    idea = store.add_idea({"brief": "Record observations", "plan": SPEC})
    key = store.create_draft(idea["id"], {"status": "generating"})
    store.save_draft(
        key, {"status": "generated"}, {**files, TARGET: "<p>Original draft</p>"}
    )
    bundle = verification.package(MODEL, files, key, CASE)
    attempt = store.create_verification(key, {"status": "running"})
    store.save_verification(
        attempt,
        {
            "status": "verified",
            "suite": "create-list-v2",
            "sha256": hashlib.sha256(bundle).hexdigest(),
        },
        bundle,
        scenario=CASE.model_dump() if saved else None,
    )
    return "/drafts/" + key, attempt


def setup(client, monkeypatch, reply=EDITED, *, saved=True):
    path, base = seed(app.state.store, saved=saved)

    async def respond(self, prompt, message, history, **kw):
        if kw.get("schema"):
            assert not saved
            return CASE.model_dump_json(), {}
        if kw.get("source"):
            data = json.loads(message)
            assert data["current_source"] == PAGE and "scenario" not in data
            return json.dumps({"tool": "create", "path": TARGET, "content": reply}), {}
        return '{"ok":true}', {}

    monkeypatch.setattr("backend.adapters.Live.request", respond)
    return (
        path,
        session(client),
        {
            **APPROVAL,
            "parent": base,
            "target": TARGET,
            "instruction": "Add a Clear form button",
            "visible": "Clear form",
        },
    )


def run_edit(client, path, headers, config):
    response = client.post(path + "/edits", headers=headers, json=config)
    assert response.status_code == 202, response.text
    row = wait(client, path + "/verifications")
    assert row["id"] == response.json()["id"]
    return row


def test_history_and_rollback(client, monkeypatch):
    seen = []

    async def check(plan, files, scenario, *, visible):
        seen.append((files[TARGET], scenario, visible))
        return 0

    monkeypatch.setattr(verification, "evaluate", check)
    path, headers, config = setup(client, monkeypatch, saved=False)
    original = client.get(path + "/release").json()
    assert original["source"] == GOOD and not original["saved_checks"]
    row = run_edit(client, path, headers, config)
    assert row["status"] == "verified", row
    assert seen == [(EDITED, CASE, "Clear form")] * 2
    release = client.get(path + "/release").json()
    assert release["source"][TARGET] == EDITED and release["saved_checks"]
    assert release["history"] == [
        {"target": TARGET, "instruction": config["instruction"]}
    ]
    assert client.get(path).json()["source"][TARGET] == "<p>Original draft</p>"
    assert client.post(path + "/edits", headers=headers, json=config).status_code == 409
    selection = {"current": row["id"], "attempt": config["parent"], "approved": True}
    assert client.post(path + "/release", json=selection).status_code == 200
    assert client.get(path + "/release").json() == original
    assert client.post(path + "/release", json=selection).status_code == 409
    assert (
        client.get(path + "/verifications/" + row["id"] + "/source.zip").status_code
        == 200
    )


@pytest.mark.parametrize("result", [(41,), (0, 45)])
def test_rejected_change_keeps_parent(client, monkeypatch, result):
    outcomes = iter(result)

    async def check(*args, **kwargs):
        return next(outcomes)

    monkeypatch.setattr(verification, "evaluate", check)
    path, headers, config = setup(client, monkeypatch)
    row = run_edit(client, path, headers, config)
    assert row["status"] == "failed"
    assert client.get(path + "/release").json()["id"] == config["parent"]
    assert (
        client.get(path + "/verifications/" + row["id"] + "/source.zip").status_code
        == 404
    )


def test_boundary_and_integrity(client, monkeypatch):
    path, headers, config = setup(client, monkeypatch)
    _, foreign = seed(app.state.store)
    for extra in [
        {"approved": False},
        {"approved": 1},
        {"target": "other.js"},
        {"target": "../app.py"},
        {"source": "ignored"},
    ]:
        assert (
            client.post(
                path + "/edits", headers=headers, json={**config, **extra}
            ).status_code
            == 422
        )
    assert (
        client.post(
            path + "/release",
            json={"approved": True, "current": config["parent"], "attempt": foreign},
        ).status_code
        == 404
    )
    with sqlite3.connect(app.state.store.path) as db:
        db.execute(
            "UPDATE release_cases SET scenario=json_set(scenario,'$.fields[0].first','94')"
        )
    row = run_edit(client, path, headers, config)
    assert row["status"] == "failed" and "reproduce" in row["stage"]
    with sqlite3.connect(app.state.store.path) as db:
        db.execute("UPDATE verifications SET archive=?", (b"broken",))
    assert client.get(path + "/release").status_code == 409


@BROWSER
@pytest.mark.parametrize(
    "expected,success", [("Clear form", True), ("Missing text", False)]
)
def test_browser_edit(client, monkeypatch, expected, success):
    path, headers, config = setup(client, monkeypatch)
    row = run_edit(client, path, headers, {**config, "visible": expected})
    assert (row["status"] == "verified") == success, row
    if success:
        assert [c["result"] for c in row["checks"]] == ["passed", "passed"]
    else:
        assert row["checks"][0]["result"] == "expectation"


@BROWSER
@pytest.mark.skipif(
    os.getenv("TEST_EDIT") != "1", reason="Opt into local Qwen follow-up edit"
)
def test_live_follow_up(client):
    from backend.workflows import Workflow

    path, parent = seed(app.state.store)
    config = {
        **APPROVAL,
        "parent": parent,
        "target": TARGET,
        "instruction": "Add a visible paragraph above the form showing the current number of saved readings. Use the exact format Reading count: N where N is rows.length. Update it inside load(). Keep the existing input, form submission and list display intact.",
        "visible": "Reading count: 1",
    }
    row = run_edit(client, path, session(client), config)
    assert row["status"] == "verified", row["stage"]
    child = client.get(path + "/release").json()
    assert child["id"] == row["id"]
    # Exercise another value and verify the count changes after a browser submission.
    case = Workflow.model_validate(
        {
            "steps": [
                {
                    "criterion": 1,
                    "method": "GET",
                    "path": "/observations",
                    "status": 200,
                    "expect": {"length": 0},
                },
                {
                    "criterion": 1,
                    "method": "POST",
                    "path": "/observations",
                    "body": {"value": 84},
                    "status": 200,
                },
                {
                    "criterion": 3,
                    "method": "POST",
                    "path": "/observations",
                    "body": {"value": -1},
                    "status": 400,
                },
                {
                    "criterion": 2,
                    "method": "GET",
                    "path": "/observations",
                    "status": 200,
                    "expect": {"length": 1},
                },
            ],
            "browser": [
                {"action": "see", "text": "Reading count: 1"},
                {"action": "fill", "target": "value", "text": "95"},
                {"action": "click", "target": "Add"},
                {"action": "see", "text": "Reading count: 2"},
                {"action": "reload"},
                {"action": "see", "text": "Reading count: 2"},
            ],
        }
    )
    case.validate_plan(MODEL)
    assert asyncio.run(verification.evaluate(MODEL, child["source"], case)) == 0
    client.post(
        path + "/release",
        json={"approved": True, "current": child["id"], "attempt": parent},
    ).raise_for_status()
    assert client.get(path + "/release").json()["source"] == GOOD


def test_next_request_has_only_current_branch(client, monkeypatch):
    async def check(*args, **kwargs):
        return 0

    monkeypatch.setattr(verification, "evaluate", check)
    path, headers, config = setup(client, monkeypatch)
    first = run_edit(client, path, headers, config)
    assert first["status"] == "verified"

    async def followup(self, prompt, message, history, **kw):
        data = json.loads(message)
        assert data["earlier_changes"] == [
            {"target": TARGET, "instruction": config["instruction"]}
        ]
        assert data["current_source"] == EDITED
        assert "visible" not in data and "scenario" not in data
        return json.dumps(
            {
                "tool": "create",
                "path": TARGET,
                "content": EDITED.replace("Clear form", "Reset form"),
            }
        ), {}

    monkeypatch.setattr("backend.adapters.Live.request", followup)
    next_config = {
        **config,
        "parent": first["id"],
        "instruction": "Rename it to Reset form",
        "visible": "Reset form",
    }
    second = run_edit(client, path, headers, next_config)
    assert second["status"] == "verified"
    assert len(client.get(path + "/release").json()["history"]) == 2
    client.post(
        path + "/release",
        json={"approved": True, "current": second["id"], "attempt": config["parent"]},
    ).raise_for_status()
    assert client.get(path + "/release").json()["history"] == []
