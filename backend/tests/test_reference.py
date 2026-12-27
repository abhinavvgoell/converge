import io
import json
import os
import zipfile

import pytest

from backend import agent
from backend.tests.test_runs import wait


@pytest.mark.parametrize("template", ["todo", "expense", "inventory"])
def test_contract(client, template):
    spec = {"title": "Check", "goal": "Organize my records", "template": template}
    project = client.post("/projects", json=spec).json()
    assert project["spec"] == spec
    preview = client.post("/projects/" + project["id"] + "/plan").json()
    assert preview["plan"]["contract"]["spec"] == spec
    assert len(preview["revision"]) == 64
    assert (
        client.post("/projects", json={**spec, "template": "unsupported"}).status_code
        == 422
    )


def test_single_worker_turn_limit(client):
    spec = {"title": "Tasks", "goal": "Track tasks", "template": "todo"}
    project = client.post("/projects", json=spec).json()
    run = client.post(f"/projects/{project['id']}/runs", json={"max_turns": 1}).json()
    url = "/runs/" + run["id"]
    assert wait(client, url)["latest"]["error"] == "Turn limit reached"
    assert client.get(url + "/usage").json()["dispatched"] == 0


def test_scoped_reference_repair(client, monkeypatch):
    spec = {"title": "Tracker", "goal": "Track spending", "template": "expense"}
    attempts = []

    async def verify(files, template):
        assert template == "expense"
        attempts.append(files)
        if len(attempts) == 1:
            raise agent.CheckFailed(20)

    monkeypatch.setattr(agent, "verify", verify)
    project = client.post("/projects", json=spec).json()
    run = client.post(f"/projects/{project['id']}/runs", json={}).json()
    url = "/runs/" + run["id"]
    assert wait(client, url)["status"] == "succeeded"
    assert len(attempts) == 2 and attempts[0]["app.py"] == attempts[1]["app.py"]
    events = client.get(url + "/events").json()
    edits = [e["data"]["path"] for e in events if e["data"].get("tool") == "edit_file"]
    assert edits == ["app.py", "index.html", "index.html"]


@pytest.mark.skipif(
    os.getenv("TEST_BROWSER") != "1", reason="Build harness-browser:local first"
)
@pytest.mark.parametrize(
    ("template", "mode"),
    [("todo", "single"), ("expense", "parallel"), ("inventory", "single")],
)
def test_reference_app(client, template, mode):
    project = client.post(
        "/projects",
        json={"title": "Check", "goal": "Track records", "template": template},
    ).json()
    path = "/projects/" + project["id"]
    preview = client.post(path + "/plan").json()
    run = client.post(path + "/runs", json={"mode": mode}).json()
    url = "/runs/" + run["id"]
    result = wait(client, url, 185)
    assert result["status"] == "succeeded", result["latest"]
    assert client.get(url + "/usage").json()["responses"] == 2
    with zipfile.ZipFile(
        io.BytesIO(client.get(url + "/artifacts/source.zip").content)
    ) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["contract_revision"] == preview["revision"]
        assert manifest["template"] == template
        assert manifest["checks"]["browser_flow"] == "passed"
        assert b"SUMMARY_EXPRESSION" not in archive.read("app.py")
        assert b"FILTER_EXPRESSION" not in archive.read("index.html")
