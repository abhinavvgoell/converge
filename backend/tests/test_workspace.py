import io
import zipfile

from backend import agent
from backend.main import app
from backend.tests.test_runs import wait


def test_workspace_entry_points(client):
    landing = client.get("/").text
    assert 'href="/workspace"' in landing
    for template in ("todo", "inventory", "expense"):
        assert f'href="/workspace#new/{template}"' in landing
    assert 'src="/ui/workspace.js"' in client.get("/workspace").text
    assert "img-src 'self' data:" in client.get("/workspace").text
    for name in (
        "workspace.css",
        "workspace.js",
        "parts.js",
        "ideas.js",
        "connections.js",
        "drafts.js",
        "verification.js",
        "release.js",
    ):
        assert client.get(f"/ui/{name}").status_code == 200
    assert client.get("/ui/backend/main.py").status_code == 404
    assert client.get("/demo.mp4").headers["content-type"] == "video/mp4"


def test_workspace_history(client):
    assert client.get("/projects").json() == []
    spec = {"title": "Tasks", "goal": "Track work", "template": "todo"}
    first, second = [client.post("/projects", json=spec).json() for _ in range(2)]
    assert client.get("/projects").json() == [second, first]
    store = app.state.store
    store.create(spec)
    ids = [store.create(spec, first["id"], {"provider": "fixture"}) for _ in range(2)]
    store.transition(ids[0], "queued", "cancelled", {})
    rows = client.get("/runs").json()
    assert [r["id"] for r in rows] == ids[::-1]
    assert [r["status"] for r in rows] == ["queued", "cancelled"]
    assert all(r["project_id"] == first["id"] and r["spec"] == spec for r in rows)
    assert all(r["created_at"] and "config" not in r for r in rows)


def test_workspace_plan_to_export(client, monkeypatch):
    async def checked(files, *, template):
        assert template == "inventory"
        assert "threshold" in files["app.py"]

    monkeypatch.setattr(agent, "verify", checked)
    spec = {"title": "Inventory", "goal": "Track stock", "template": "inventory"}
    project = client.post("/projects", json=spec).json()
    path = "/projects/" + project["id"]
    plan = client.post(path + "/plan", json={}).json()
    options = {"mode": "parallel", "provider": "fixture", "context_mode": "retrieval"}
    run = client.post(path + "/runs", json=options).json()
    url = "/runs/" + run["id"]
    result = wait(client, url, 45)
    assert result["status"] == "succeeded", result
    assert result["latest"]["contract_revision"] == plan["revision"]
    history = client.get("/runs").json()
    assert history[0]["id"] == run["id"] and history[0]["status"] == "succeeded"
    events = client.get(url + "/events?after=0").json()
    cursor = events[1]["sequence"]
    assert client.get(f"{url}/events?after={cursor}").json() == events[2:]
    assert client.get(url + "/usage").json()["dispatched"] == 2
    assert len(client.get(url + "/artifacts").json()) == 5
    preview = client.get(url + "/artifacts/files/index.html")
    assert preview.headers["content-type"] == "application/json"
    download = client.get(url + "/artifacts/source.zip")
    assert "attachment" in download.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        assert archive.read("index.html").decode() == preview.json()["content"]
