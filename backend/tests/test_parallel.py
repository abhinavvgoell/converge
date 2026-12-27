import io
import os
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.agent import starter
from backend.main import app
from backend.tests.test_runs import wait
from backend.workspaces import IntegrationError, Workspace, git


def test_worktree_isolation(tmp_path):
    sources = starter()
    ws = Workspace(tmp_path, sources, "revision")
    patches = {}
    for role, path in [("backend", "app.py"), ("frontend", "index.html")]:
        patches[role] = ws.commit(role, {path: sources[path] + "\n# changed"})
    assert (tmp_path / "frontend" / "app.py").read_text() == sources["app.py"]
    patches["frontend"]["revision"] = "stale"
    with pytest.raises(IntegrationError):
        ws.integrate(patches)
    assert git(ws.main, "rev-parse", "HEAD") == ws.base
    patches["frontend"]["revision"] = "revision"
    (ws.main / "index.html").write_text("conflicting changes")
    git(ws.main, "commit", "-am", "Conflict")
    with pytest.raises(IntegrationError, match="merge"):
        ws.integrate(patches)


@pytest.mark.skipif(os.getenv("TEST_DOCKER") != "1", reason="Set TEST_DOCKER=1")
def test_parallel_build(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as client:
        spec = {"title": "Study", "goal": "Show task count"}
        project = client.post("/projects", json=spec).json()
        path = "/projects/" + project["id"]
        preview = client.post(path + "/plan").json()
        run = client.post(path + "/runs", json={"mode": "parallel"}).json()
        url = "/runs/" + run["id"]
        result = wait(client, url, 60)
        assert result["status"] == "succeeded", result
        events = [
            e["data"] for e in client.get(url + "/events").json() if "task" in e["data"]
        ]
        assert {e["revision"] for e in events} == {preview["revision"]}
        times = {(e["task"], e["type"]): e["elapsed_ms"] for e in events}
        roles = ["backend", "frontend"]
        overlap = min(times[r, "finished"] for r in roles) - max(
            times[r, "started"] for r in roles
        )
        print("Worker overlap ms", overlap)
        assert overlap > 0
        assert times["integration", "started"] >= max(
            times[r, "finished"] for r in roles
        )
        with zipfile.ZipFile(
            io.BytesIO(client.get(url + "/artifacts/source.zip").content)
        ) as archive:
            assert b"/summary" in archive.read("index.html")
            assert b"/summary" in archive.read("app.py")
