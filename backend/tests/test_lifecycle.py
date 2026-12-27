from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.store import Conflict, Store


def test_project_events_cancel_and_restart(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as client:
        spec = {"title": "Tasks", "goal": "Track tasks"}
        project = client.post("/projects", json=spec).json()
        assert client.get("/projects/" + project["id"]).json()["spec"] == spec
        assert client.get("/runs/absent").status_code == 404
        store = app.state.store
        stopped = store.create(spec, project["id"])
        pending = store.create(spec)
        store.transition(pending, "queued", "running", {})
        for _ in range(2):
            assert (
                client.post(f"/runs/{stopped}/cancel").json()["status"] == "cancelled"
            )
        with pytest.raises(Conflict):
            store.transition(stopped, "cancelled", "running", {})
    with TestClient(app) as client:
        assert client.post(f"/runs/{pending}/cancel").status_code == 409
        assert client.get(f"/runs/{pending}").json()["status"] == "interrupted"
        assert client.get(f"/runs/{stopped}").json()["status"] == "cancelled"
        assert len(client.get(f"/runs/{pending}/events?after=2").json()) == 1


def test_one_claim_and_atomic_bundle(tmp_path):
    store = Store(tmp_path / "db")
    run_id = store.create({})

    def claim(_):
        try:
            store.transition(run_id, "queued", "running", {})
            return True
        except Conflict:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(claim, range(2))) == 1
    store.transition(run_id, "running", "verifying", {})
    with pytest.raises(TypeError):
        store.transition(
            run_id, "verifying", "succeeded", {"invalid": object()}, bundle=b"partial"
        )
    with pytest.raises(KeyError):
        store.bundle(run_id)
    store.transition(run_id, "verifying", "succeeded", {}, bundle=b"complete")
    assert store.bundle(run_id) == b"complete"
    assert [e["sequence"] for e in store.events(run_id)] == [1, 2, 3, 4]
