import asyncio
import os
import sqlite3
import subprocess
import sys
from threading import Event

import pytest
from fastapi.testclient import TestClient

from backend import agent
from backend.main import app
from backend.planning import Plan
from backend.tests.test_runs import read_zip, submit, wait


def events(client, url, kind):
    return [
        e["data"]
        for e in client.get(url + "/events").json()
        if e["data"].get("type") == kind
    ]


def test_abrupt_process_exit(tmp_path, monkeypatch):
    # Exit a disposable fixture supervisor before verification. No shutdown hooks run.
    script = """
import asyncio, os, sys
from pathlib import Path
from backend import agent
from backend.store import Store
store = Store(Path(sys.argv[1]) / ".runs/state.sqlite")
spec = {"title": "Crash", "goal": "Track tasks"}
run_id = store.create(spec, store.add_project(spec)["id"], agent.RunOptions(max_calls=3).model_dump())
async def stop(files):
    print(run_id, flush=True)
    os._exit(41)
agent.verify = stop
asyncio.run(agent.execute(store, run_id, agent.Offline()))
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)],
        cwd=agent.ROOT,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert child.returncode == 41, child.stderr
    url = "/runs/" + child.stdout.strip()
    monkeypatch.chdir(tmp_path)

    async def check(files):
        assert "<h1>Crash</h1>" in files["index.html"]

    monkeypatch.setattr(agent, "verify", check)
    with TestClient(app) as client:
        assert client.get(url).json()["status"] == "interrupted"
        assert client.post(url + "/resume").status_code == 202
        assert wait(client, url)["status"] == "succeeded"
        assert client.get(url + "/usage").json()["dispatched"] == 3
        assert len(events(client, url, "verified")) == 1


def test_resume_partial_build(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    original = agent.Offline.complete
    committed = Event()
    save = agent.Checkpoints.save

    def signal(self, node, *args, **kwargs):
        save(self, node, *args, **kwargs)
        if node == "backend":
            committed.set()

    async def block(worker, *args):
        if worker.role == "frontend":
            await asyncio.sleep(60)
        return await original(worker, *args)

    async def check(files, *, summary):
        assert summary and "len(items())" in files["app.py"]

    if os.getenv("TEST_DOCKER") != "1":
        monkeypatch.setattr(agent, "verify", check)
    monkeypatch.setattr(agent.Checkpoints, "save", signal)
    monkeypatch.setattr(agent.Offline, "complete", block)
    with TestClient(app) as client:
        url = submit(client, mode="parallel", max_calls=3)
        assert committed.wait(20)
        assert client.post(url + "/resume").status_code == 409
    monkeypatch.setattr(agent.Offline, "complete", original)
    with TestClient(app) as client:
        assert client.get(url).json()["status"] == "interrupted"
        assert client.get(url + "/artifacts").status_code == 409
        assert client.post(url + "/resume").status_code == 202
        assert client.post(url + "/resume").status_code == 409
        result = wait(client, url, 60)
        assert result["status"] == "succeeded", result
        assert [e["node"] for e in events(client, url, "restored")] == ["backend"]
        assert [e["call"] for e in events(client, url, "dispatch")] == [1, 2, 3]
        assert client.get(url + "/usage").json()["responses"] == 2
        assert "Task count" in read_zip(client, url)
        assert not app.state.store.checkpoints(result["id"])
        assert client.post(url + "/resume").status_code == 409


@pytest.mark.parametrize("change", ["none", "contract", "corrupt"])
def test_restart_during_checks(tmp_path, monkeypatch, change):
    monkeypatch.chdir(tmp_path)
    verifying = Event()

    async def pause(files, **kwargs):
        verifying.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(agent, "verify", pause)
    with TestClient(app) as client:
        url = submit(client, mode="parallel")
        assert verifying.wait(20)
        old = events(client, url, "checkpoint")[-1]["revision"]
    if change == "contract":
        original = agent.plan_for

        def revised(spec):
            plan = original(spec)
            contract = plan.contract.model_copy(
                update={"entity": "Task(id:int,title:str,done:bool)"}
            )
            return Plan.model_validate({**plan.model_dump(), "contract": contract})

        monkeypatch.setattr(agent, "plan_for", revised)
    if change == "corrupt":
        with sqlite3.connect(".runs/state.sqlite") as db:
            db.execute("UPDATE checkpoints SET contents='{}' WHERE task='integration'")

    async def check(files, **kwargs):
        assert "/summary" in files["app.py"]

    monkeypatch.setattr(agent, "verify", check)
    with TestClient(app) as client:
        assert client.post(url + "/resume").status_code == 202
        result = wait(client, url, 30)
        assert result["status"] == "succeeded", result
        assert len(events(client, url, "verified")) == 1
        if change == "none":
            assert [e["node"] for e in events(client, url, "restored")] == [
                "integration"
            ]
            assert len(events(client, url, "merged")) == 1
            assert client.get(url + "/usage").json()["dispatched"] == 2
        else:
            assert not events(client, url, "restored")
            (invalid,) = events(client, url, "invalidated")
            assert invalid["nodes"] == ["backend", "frontend", "integration"]
            assert invalid["reason"] == (
                "inputs_changed" if change == "contract" else "digest_mismatch"
            )
            assert client.get(url + "/usage").json()["dispatched"] == 4
            assert (result["latest"]["contract_revision"] != old) == (
                change == "contract"
            )


def test_resume_keeps_repair_limit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    repaired = Event()
    checks = []

    async def fail(files):
        checks.append(files)
        if len(checks) == 2:
            repaired.set()
            await asyncio.sleep(60)
        raise agent.CheckFailed(17)

    monkeypatch.setattr(agent, "verify", fail)
    with TestClient(app) as client:
        url = submit(client, max_repairs=1)
        assert repaired.wait(10)
    with TestClient(app) as client:
        assert client.post(url + "/resume").status_code == 202
        assert wait(client, url)["status"] == "failed"
        assert len(checks) == 3 and checks[1] == checks[2]
        assert client.get(url + "/usage").json()["repairs"] == 1
        assert client.post(url + "/resume").status_code == 409
        assert client.post("/runs/missing/resume").status_code == 404
