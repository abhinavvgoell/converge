import asyncio
import hashlib
import io
import json
import os
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend import agent
from backend.main import app

SPEC = {
    "title": "Study",
    "goal": "Change the heading in index.html from <h1>Tasks</h1> to <h1>Study sessions</h1> in one edit. Set final true.",
}


def submit(api, **options):
    project = api.post("/projects", json=SPEC).json()
    response = api.post(f"/projects/{project['id']}/runs", json=options)
    assert response.status_code == 202, response.text
    return "/runs/" + response.json()["id"]


def wait(api, url, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = api.get(url).json()
        if result["status"] not in {"queued", "running", "verifying"}:
            return result
        time.sleep(0.05)
    pytest.fail("Run did not finish")


def read_zip(api, url):
    result = api.get(url + "/artifacts/source.zip")
    assert result.status_code == 200
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert set(archive.namelist()) == {
            "manifest.json",
            "app.py",
            "index.html",
            "README.md",
            "requirements.txt",
        }
        for key, digest in manifest["sha256"].items():
            assert hashlib.sha256(archive.read(key)).hexdigest() == digest
        return archive.read("index.html").decode()


def test_fixture_flow(client, monkeypatch):
    checked = []

    async def check(files):
        checked.append(files)

    monkeypatch.setattr(agent, "verify", check)
    url = submit(client)
    assert wait(client, url)["status"] == "succeeded"
    assert read_zip(client, url) == checked[0]["index.html"]
    events = client.get(url + "/events").json()
    assert [e["status"] for e in events[-2:]] == ["verifying", "succeeded"]
    assert client.post(url + "/cancel").status_code == 409


def test_artifact_api(client, monkeypatch):
    async def checked(files):
        assert set(files) == {"app.py", "index.html"}

    monkeypatch.setenv("HARNESS_API_KEY", "private-test-key")
    monkeypatch.setattr(agent, "verify", checked)
    url = submit(client)
    assert wait(client, url)["status"] == "succeeded"
    base = url + "/artifacts"
    entries = client.get(base).json()
    assert len(entries) == 5
    assert client.get(base + "/files/.env").status_code == 404
    with zipfile.ZipFile(
        io.BytesIO(client.get(base + "/source.zip").content)
    ) as archive:
        for entry in entries:
            response = client.get(base + "/files/" + entry["name"])
            assert response.headers["content-type"] == "application/json"
            content = response.json()["content"].encode()
            assert len(content) == entry["bytes"]
            assert content == archive.read(entry["name"])
            assert b"private-test-key" not in content


def test_limit_and_invalid_request(client):
    assert client.post("/projects/absent/runs", json={}).status_code == 404
    assert (
        client.post("/projects/absent/runs", json={"max_turns": 13}).status_code == 422
    )
    url = submit(client, max_turns=1)
    assert wait(client, url)["latest"]["error"] == "Turn limit reached"
    assert client.get(url + "/artifacts").status_code == 409
    assert client.get(url + "/artifacts/files/app.py").status_code == 409
    assert client.get(url + "/artifacts/source.zip").status_code == 409


def test_model_output_is_untrusted(client, monkeypatch):
    async def bad(*args):
        return json.dumps(
            {"tool": "write_file", "path": "../evil", "content": "bad", "final": True}
        ), None

    monkeypatch.setattr(agent.Offline, "complete", bad)
    url = submit(client)
    assert wait(client, url)["latest"]["error"] == "Invalid tool request"
    assert (
        len(
            [
                e
                for e in client.get(url + "/events").json()
                if e["data"].get("type") == "model"
            ]
        )
        == 2
    )


def test_cancel_pending_call(client, monkeypatch):
    async def slow(*args):
        await asyncio.sleep(60)

    monkeypatch.setattr(agent.Offline, "complete", slow)
    url = submit(client)
    run = client.get(url).json()
    assert (
        client.post(f"/projects/{run['project_id']}/runs", json={}).status_code == 409
    )
    assert client.post(url + "/cancel").json()["status"] == "cancelled"
    assert client.get(url + "/artifacts/source.zip").status_code == 409


def test_verification_failure(client, monkeypatch):
    async def broken(files):
        raise RuntimeError("sensitive text")

    monkeypatch.setattr(agent, "verify", broken)
    url = submit(client)
    run = wait(client, url)
    assert run["status"] == "failed"
    assert run["latest"]["stage"] == "verifying"
    assert "sensitive text" not in client.get(url + "/events").text
    assert client.get(url + "/artifacts/source.zip").status_code == 409


def test_missing_model(client, monkeypatch):
    monkeypatch.delenv("HARNESS_MODEL", raising=False)
    project = client.post("/projects", json=SPEC).json()
    assert (
        client.post(
            f"/projects/{project['id']}/runs", json={"provider": "live"}
        ).status_code
        == 422
    )


@pytest.mark.skipif(os.getenv("TEST_DOCKER") != "1", reason="Set TEST_DOCKER=1")
def test_offline_docker(client):
    url = submit(client)
    assert wait(client, url, 30)["status"] == "succeeded"
    assert "<h1>Study</h1>" in read_zip(client, url)


def test_download_after_restart(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    async def checked(files):
        assert set(files) == {"index.html", "app.py"}

    monkeypatch.setattr(agent, "verify", checked)
    with TestClient(app) as first:
        url = submit(first)
        result = wait(first, url)
        assert result["status"] == "succeeded"
        contents = read_zip(first, url)
    with TestClient(app) as second:
        assert second.get(url).json() == result
        assert read_zip(second, url) == contents


@pytest.mark.skipif(
    os.getenv("TEST_LIVE") != "1", reason="Set TEST_LIVE=1 to use the configured model"
)
def test_live_docker(client):
    url = submit(client, provider="live")
    result = wait(client, url, 190)
    events = client.get(url + "/events").json()
    calls = [e["data"] for e in events if e["data"].get("type") == "model"]
    print(calls)
    assert result["status"] == "succeeded", result
    assert calls
    assert "<h1>Study sessions</h1>" in read_zip(client, url)
