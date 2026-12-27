"""Paired fault injections on known fixtures. No generated source runs on the host."""

import asyncio
import hashlib
import json
import os
from copy import deepcopy

import pytest

from backend import verification as v
from backend.main import app
from backend.tests.test_acceptance import BROWSER
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL
from backend.tests.test_workflows import CALC, DOUBLE
from backend.workflows import Workflow
from scripts.heldout import CASES, design, fixture, scenario
from scripts.paired_edits import wait


def test_repair_diagnostic_uses_declared_route_only():
    plan = CALC.model_copy(update={"endpoints": ["POST /jobs/{id}"]})
    data = deepcopy(DOUBLE)
    data["steps"][0].update(path="/jobs/private123", body={"value": "private456"})
    workflow = Workflow.model_validate(data)
    workflow.validate_plan(plan)
    hint = v.plan_diagnostic(plan, workflow, 60)
    assert "POST /jobs/{id}" in hint and "success status" in hint
    assert "private" not in hint and "26" not in hint
    assert not v.plan_diagnostic(plan, workflow, 125)


def test_repair_uses_control_or_script_owner():
    data = CALC.model_dump()
    data["tasks"][1]["files"] = ["about.html", "static/index.html"]
    data["tasks"].append(
        {
            "id": "events",
            "role": "frontend",
            "description": "Handle events",
            "files": ["actions.js"],
            "depends_on": ["screen"],
        }
    )
    plan = v.Design.model_validate(data)
    workflow = Workflow.model_validate(DOUBLE)
    assert v.target_for(plan, 80, workflow) == "static/index.html"
    assert v.target_for(plan, 81, workflow) == "static/index.html"
    assert v.target_for(plan, 82, workflow) == "actions.js"
    assert v.target_for(plan, 125, workflow) is None
    assert "Amount" not in v.plan_diagnostic(plan, workflow, 80)
    assert "42" not in v.plan_diagnostic(plan, workflow, 82)
    data["tasks"].pop()
    assert (
        v.target_for(v.Design.model_validate(data), 82, workflow) == "static/index.html"
    )


@BROWSER
@pytest.mark.parametrize(
    "live",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                os.getenv("TEST_PLAN_REPAIR") != "1",
                reason="Opt into local Qwen repairs",
            ),
        ),
    ],
    ids=["fixture", "ollama"],
)
@pytest.mark.parametrize(
    "case", json.loads(CASES.read_bytes()), ids=lambda c: c["slug"]
)
def test_repair_controlled_fault(client, monkeypatch, case, live):
    plan = design(case)
    workflow = scenario(case, plan)
    original = {path: fixture(case, path) for path in ("app.py", "index.html")}
    broken = original.copy()
    if case["slug"] == "initials":
        target, failure, hint = "app.py", "api", "rejection condition"
        broken[target] = original[target].replace("not x.strip()", "not x")
    else:
        target, failure, hint = "index.html", "interaction", "visible DOM update"
        broken[target] = original[target].replace(").cartons", ").wrong")
    assert broken != original
    calls = []

    async def respond(adapter, prompt, message, history, **kw):
        if not kw.get("source"):
            return '{"ok":true}', {}
        if failure == "api":
            assert "smallest correction" in prompt and "@app.get(" not in prompt
        calls.append(json.loads(message))
        return json.dumps(
            {"tool": "create", "path": target, "content": original[target]}
        ), {}

    if not live:
        monkeypatch.setattr("backend.adapters.Live.request", respond)
    headers = session(client)

    async def frozen(*args):
        return workflow

    monkeypatch.setattr(v, "derive_workflow", frozen)
    store = app.state.store
    idea = store.add_idea({"brief": case["brief"], "plan": plan.model_dump()})
    key = store.create_draft(idea["id"], {"status": "generating"})
    store.save_draft(key, {"status": "generated"}, broken)
    path = "/drafts/" + key
    response = client.post(
        path + "/verifications",
        headers=headers,
        json={**APPROVAL, "suite": "plan", "repairs": 1},
    ).raise_for_status()
    row = wait(client, path, response.json()["id"])
    assert [check["result"] for check in row["checks"]] == [
        failure,
        "passed",
        "passed",
    ], row
    assert row["status"] == "verified"
    assert row["checks"][-1]["phase"] == "replay"
    assert [r["path"] for r in row["repairs"]] == [target]
    if not live:
        assert len(calls) == 1 and hint in calls[0]["failure"]
        assert "scenario" not in calls[0] and "steps" not in calls[0]
        for value, _ in case["browser"]:
            assert value not in json.dumps(calls[0])
        assert "da Silva" not in json.dumps(calls[0])
    assert client.get(path).json()["source"] == broken
    release = client.get(path + "/release").raise_for_status().json()
    assert release["id"] == row["id"]
    files = release["source"]
    assert [name for name in broken if broken[name] != files[name]] == [target]
    archive = client.get(
        path + "/verifications/" + row["id"] + "/source.zip"
    ).raise_for_status()
    assert hashlib.sha256(archive.content).hexdigest() == row["sha256"]
    unpacked = v.unpack(archive.content, files)
    assert asyncio.run(v.evaluate(plan, unpacked, workflow)) == 0


def test_plan_stops_after_failed_repair(client, monkeypatch):
    async def respond(adapter, prompt, message, history, **kw):
        if kw.get("source"):
            return json.dumps(
                {"tool": "create", "path": "app.py", "content": "# still wrong"}
            ), {}
        if kw.get("schema"):
            return json.dumps(DOUBLE), {}
        return '{"ok":true}', {}

    attempts = []

    async def fail(plan, files, workflow):
        attempts.append(workflow.model_dump())
        return 60

    monkeypatch.setattr("backend.adapters.Live.request", respond)
    monkeypatch.setattr(v, "evaluate", fail)
    headers = session(client)
    store = app.state.store
    idea = store.add_idea({"brief": "Double a number", "plan": CALC.model_dump()})
    key = store.create_draft(idea["id"], {"status": "generating"})
    store.save_draft(
        key,
        {"status": "generated"},
        {"app.py": "# wrong", "static/index.html": "<p>Example</p>"},
    )
    path = "/drafts/" + key
    attempt = (
        client.post(
            path + "/verifications",
            headers=headers,
            json={**APPROVAL, "suite": "plan", "repairs": 1},
        )
        .raise_for_status()
        .json()["id"]
    )
    row = wait(client, path, attempt)
    assert row["status"] == "failed"
    assert len(row["repairs"]) == 1
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert client.get(path + "/release").json() is None
    assert (
        client.get(path + "/verifications/" + attempt + "/source.zip").status_code
        == 404
    )
