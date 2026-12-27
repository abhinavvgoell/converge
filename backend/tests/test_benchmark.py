import os

import pytest

from backend import agent
from backend.reference import Blueprint
from scripts.benchmark import distribution, overlap, schedule, summarize, trial


def test_randomization_is_balanced_and_repeatable():
    order = schedule(3, 610)
    assert len(order) == len(set(order)) == 27
    assert order == schedule(3, 610)
    assert order != schedule(3, 42)
    assert distribution([]) is None
    assert distribution([200])["iqr"] == 0
    assert distribution([90, 50, 60, 70, 80]) == {
        "median": 70,
        "q1": 60,
        "q3": 80,
        "iqr": 20,
    }
    assert overlap([]) is None
    events = [
        {"task": role, "type": kind, "elapsed_ms": ms}
        for role, start, stop in [("backend", 2, 16), ("frontend", 10, 25)]
        for kind, ms in [("started", start), ("finished", stop)]
    ]
    assert overlap(events) == 6


def test_measure_failure_and_targeted_recovery(client, monkeypatch):
    checks = []

    async def fail_first(files, **kwargs):
        checks.append(files)
        if len(checks) == 1:
            raise agent.CheckFailed(19)

    monkeypatch.setattr(agent, "verify", fail_first)
    rows = []
    for mode in ["single", "parallel", "parallel_repair"]:
        checks.clear()
        row = trial(client, "expense", mode, 1, "fixture")
        rows.append(row)
        assert row["input_tokens"] is None and row["estimated_usd"] is None
        assert row["check_failures"] == [19]
        if mode == "parallel_repair":
            assert row["repairs"] == 1 and row["calls"] == 3
            assert len(row["artifact_sha"]) == 64
        else:
            assert row["status"] == "failed" and row["artifact_sha"] is None
            assert row["calls"] == 2
    assert len({row["contract_revision"] for row in rows}) == 1
    assert len({row["starter_sha"] for row in rows}) == 1
    assert len({row["run_id"] for row in rows}) == 3
    results = summarize(rows)
    assert results["single"]["passed"] == 0 and results["single"]["runs"] == 1
    assert results["parallel"]["passed"] == 0
    assert results["parallel_repair"]["passed"] == 1


@pytest.mark.skipif(
    os.getenv("TEST_BROWSER") != "1", reason="Requires sandbox and Chromium"
)
@pytest.mark.parametrize("template", ["todo", "expense", "inventory"])
def test_bad_summary_with_and_without_repair(client, monkeypatch, template):
    """Inject a faulty worker response. Keep the real acceptance gate untouched."""
    original = Blueprint.example
    roles = []

    def wrong_once(blueprint, role):
        roles.append(role)
        if role == "backend" and roles.count(role) == 1:
            return "-1"
        return original(blueprint, role)

    monkeypatch.setattr(Blueprint, "example", wrong_once)
    for mode in ("parallel", "parallel_repair"):
        roles.clear()
        row = trial(client, template, mode, 1, "fixture")
        assert row["check_failures"] == [19]
        assert roles.count("frontend") == 1
        url = "/runs/" + row["run_id"]
        if mode == "parallel":
            assert row["status"] == "failed" and row["repairs"] == 0
            assert client.get(url + "/artifacts").status_code == 409
        else:
            assert row["status"] == "succeeded" and row["repairs"] == 1
            assert roles.count("backend") == 2
            changes = [
                event["data"]["path"]
                for event in client.get(url + "/events").json()
                if event["data"].get("type") == "repair_applied"
            ]
            assert changes == ["app.py"]
