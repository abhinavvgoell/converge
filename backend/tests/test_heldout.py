import json
import os

import pytest
from pydantic import ValidationError

from backend.main import app
from backend.tests.test_acceptance import BROWSER
from backend.tests.test_connections import session
from backend.workflows import Workflow
from scripts import heldout
from scripts.heldout import CASES, MODEL_CASES, conditions, design, overlap, scenario


@pytest.mark.parametrize(
    "case",
    json.loads(CASES.read_bytes()) + json.loads(MODEL_CASES.read_bytes()),
    ids=lambda c: c["slug"],
)
def test_frozen_plan_and_examples(case):
    plan = design(case)
    assert len(plan.tasks) == 2 and not any(t.depends_on for t in plan.tasks)
    workflow = scenario(case, plan)
    assert workflow.steps[0].body[case["field"]] == case["examples"][0][0]
    assert workflow.steps[-1].body[case["field"]] == case["invalid_input"]
    assert Workflow.model_validate_json(workflow.model_dump_json()) == workflow
    assert sum(a.action == "click" for a in workflow.browser) == 2
    assert all(value not in plan.model_dump_json() for value, _ in case["browser"])
    raw = workflow.model_dump()
    raw["steps"][0]["command"] = "no"
    with pytest.raises(ValidationError):
        Workflow.model_validate(raw)


def test_timing_only_counts_simultaneous_requests():
    calls = [
        {"target": "app.py", "start_ms": 1, "end_ms": 7},
        {"target": "index.html", "start_ms": 4, "end_ms": 9},
        {"target": "app.py", "start_ms": 10, "end_ms": 11},
    ]
    assert overlap(calls) == 3
    assert overlap(calls[1:]) == 0


def test_model_order_and_equal_limits():
    pairs = conditions(0, True)
    assert pairs == [
        ("parallel", "qwen2.5-coder:3b", 1),
        ("parallel", "qwen2.5-coder:7b", 1),
    ]
    assert conditions(1, True) == pairs[::-1]
    assert conditions(0, False) == [
        ("single", "qwen2.5-coder:3b", 0),
        ("parallel", "qwen2.5-coder:3b", 0),
    ]
    assert conditions(1, False) == conditions(0, False)[::-1]


@BROWSER
def test_comparison_replays_repaired_source(client, monkeypatch):
    case = json.loads(MODEL_CASES.read_bytes())[0]
    plan = design(case)
    workflow = scenario(case, plan)
    original = heldout.fixture
    injected = False

    def broken_once(case, target):
        nonlocal injected
        content = original(case, target)
        if target == "app.py" and not injected:
            injected = True
            return content.replace("x<=0", "False")
        return content

    async def probe(*args, **kwargs):
        assert not kwargs.get("source"), "Offline run attempted a model call"
        return '{"ok":true}', None

    monkeypatch.setattr(heldout, "fixture", broken_once)
    monkeypatch.setattr(heldout.Ollama, "request", probe)
    headers = session(client, model=heldout.MODELS[1])
    idea = app.state.store.add_idea({"brief": case["brief"], "plan": plan.model_dump()})
    row = heldout.measure(
        client,
        headers,
        idea["id"],
        case,
        plan,
        workflow,
        "parallel",
        False,
        model=heldout.MODELS[1],
        repairs=1,
    )
    assert row["overlap_ms"] == 0
    assert not row["first_pass"] and row["verified"]
    assert row["repairs"] == ["app.py"]
    assert row["archive_sha256"] and row["failure"] is None
    assert [c["result"] for c in row["checks"]] == ["api", "passed", "passed"]


@BROWSER
@pytest.mark.skipif(
    os.getenv("TEST_LOCAL_CAPACITY") != "1",
    reason="Opt into local Qwen 7B scheduling replay",
)
def test_local_capacity_shelf_replay(client):
    case = next(c for c in json.loads(MODEL_CASES.read_bytes()) if c["slug"] == "shelf")
    plan = design(case)
    workflow = scenario(case, plan)
    model = heldout.MODELS[1]
    headers = session(client, model=model)
    idea = app.state.store.add_idea({"brief": case["brief"], "plan": plan.model_dump()})
    row = heldout.measure(
        client,
        headers,
        idea["id"],
        case,
        plan,
        workflow,
        "parallel",
        True,
        model=model,
        repairs=1,
    )
    print(json.dumps(row, indent=2))
    assert {c["target"] for c in row["calls"]} == {"app.py", "index.html"}
    assert row["overlap_ms"] == 0 and row["draft"] == "generated"
    assert row["verified"] and row["archive_sha256"]
