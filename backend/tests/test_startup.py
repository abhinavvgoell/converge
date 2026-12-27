import asyncio
import json
import os
import subprocess
from copy import deepcopy
from threading import Event

import pytest

from backend import sandbox, startup
from backend.ideas import Design
from backend.main import app
from backend.store import Store
from backend.tests.test_drafts import APPROVAL, setup, wait_for
from backend.tests.test_ideas import PLAN

DOCKER = pytest.mark.skipif(
    os.getenv("TEST_DOCKER") != "1", reason="Requires local Docker image"
)
APP = """from fastapi import FastAPI
from fastapi.responses import FileResponse
app = FastAPI()

@app.get("/")
def home():
    return FileResponse("static/index.html")
"""
HTML = "<!doctype html><title>Pottery studio</title>"
FILES = {"app.py": APP, "static/index.html": HTML}
CONSENT = {"approved": True}


def saved(files):
    store = app.state.store
    idea = store.add_idea({"brief": "Book pottery lessons", "plan": PLAN})
    key = store.create_draft(idea["id"], {"status": "generating"})
    if files is not None:
        store.save_draft(key, {"status": "generated"}, files)
    return "/drafts/" + key


@pytest.mark.parametrize(
    "files",
    [
        None,
        {"app.py": APP},
        {**FILES, "other.js": "x"},
        {**FILES, "../test.py": "x"},
        {**FILES, "app.py": "x" * 65537},
    ],
)
def test_refuse_invalid_drafts(client, monkeypatch, files):
    monkeypatch.setattr(
        startup, "run_container", lambda *args: pytest.fail("Unexpected execution")
    )
    path = saved(files) + "/startup"
    assert client.post(path, json=CONSENT).status_code == 409
    assert client.get(path).json() is None


def test_startup_api(client, monkeypatch):
    sent = []

    def fake(payload, script, timeout, stop):
        assert script == startup.SCRIPT and timeout == 20
        sent.append(json.loads(payload))
        return 0, b"untrusted response"

    monkeypatch.setattr(startup, "run_container", fake)
    url = saved(FILES)
    path = url + "/startup"
    original = client.get(url).json()
    assert client.get(path).json() is None
    for body in [
        {},
        {"approved": False},
        {"approved": 1},
        {**CONSENT, "command": "other"},
    ]:
        assert client.post(path, json=body).status_code == 422
    assert (
        client.post(
            path, json=CONSENT, headers={"Origin": "https://other.example"}
        ).status_code
        == 403
    )
    app.state.tasks["busy"] = True
    try:
        assert client.post(path, json=CONSENT).status_code == 409
    finally:
        app.state.tasks.pop("busy")
    assert not sent
    result = client.post(path, json=CONSENT).raise_for_status().json()
    assert sent == [{"files": FILES, "entry": "app.py"}]
    assert result["outcome"] == "started" and "untrusted" not in str(result)
    assert result == client.get(path).json()
    assert Store(app.state.store.path).startup(original["id"])["outcome"] == "started"
    assert client.get(url).json() == original
    assert client.get("/runs").json() == []
    assert not app.state.tasks

    def missing(*_):
        raise FileNotFoundError("sensitive information")

    monkeypatch.setattr(startup, "run_container", missing)
    failed = client.post(path, json=CONSENT).json()
    assert failed["outcome"] == "unavailable" and "sensitive" not in str(failed)
    assert client.get(path).json() == failed


def test_job_cancellation_waits_for_cleanup():
    started, done = Event(), Event()

    def slow(*, stop):
        started.set()
        assert stop.wait(3)
        done.set()

    async def exercise():
        job = asyncio.create_task(sandbox.bounded_job(slow))
        assert await asyncio.to_thread(started.wait, 3)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert done.is_set()

    asyncio.run(exercise())


@DOCKER
def test_generate_and_boot_isolated_app(client, monkeypatch):
    monkeypatch.setenv("HARNESS_API_KEY", "dummy-host-key")
    isolated = (
        """import os, sqlite3
from pathlib import Path
assert os.getuid() == 65534 and "HARNESS_API_KEY" not in os.environ
assert set(os.listdir("/sys/class/net")) == {"lo"}
assert not Path("/var/run/docker.sock").exists()
assert "ro" in next(line.split()[3] for line in Path("/proc/mounts").read_text().splitlines() if line.split()[1] == "/").split(",")
assert not Path("studio.db").exists()
with sqlite3.connect("studio.db") as conn:
    conn.execute("CREATE TABLE classes (seats integer)")
    conn.execute("INSERT INTO classes VALUES (4)")
    assert conn.execute("SELECT seats FROM classes").fetchone()[0] == 4
"""
        + APP
    )
    files = {**FILES, "app.py": isolated}

    async def respond(ctx):
        return "```\n" + files[ctx["requested_file"]] + "\n```"

    path, headers = setup(client, monkeypatch, respond)
    key = client.post(path, json=APPROVAL, headers=headers).json()["id"]
    draft = wait_for(client, key)
    assert draft["status"] == "generated"
    for _ in range(2):
        result = client.post("/drafts/" + key + "/startup", json=CONSENT).json()
        assert result["outcome"] == "started", result
    assert client.get("/drafts/" + key).json() == draft


@DOCKER
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from sqlalchemy import Column\n" + APP, "dependency"),
        ("import fastapi, requests\n" + APP, "dependency"),
        ("def invalid(", "syntax"),
        ("raise SystemExit(0)", "startup"),
        ("from fastapi import FastAPI\napp = FastAPI()", "homepage"),
        (
            APP.replace('FileResponse("static/index.html")', '{"wrong":"type"}'),
            "homepage",
        ),
    ],
)
def test_docker_failures(source, expected):
    args = startup.prepare(Design.model_validate(PLAN), {**FILES, "app.py": source})
    assert startup.check(*args).outcome == expected


@DOCKER
def test_nested_entry_and_dependency_preflight():
    plan = deepcopy(PLAN)
    plan["tasks"][0]["files"] = ["service/main.py", "service/data.py"]
    sources = {
        "service/main.py": "from .data import text\n" + APP,
        "service/data.py": "text = 'hello'",
        "static/index.html": HTML,
    }
    design = Design.model_validate(plan)
    entry, payload = startup.prepare(design, sources)
    assert (
        entry == "service/main.py"
        and startup.check(entry, payload).outcome == "started"
    )
    sources["service/main.py"] = APP
    sources["service/data.py"] = "import sqlalchemy"
    assert startup.check(*startup.prepare(design, sources)).outcome == "dependency"


@DOCKER
def test_timeout_removes_container(monkeypatch):
    from uuid import uuid4

    token = uuid4()
    monkeypatch.setattr(sandbox, "uuid4", lambda: token)
    args = startup.prepare(
        Design.model_validate(PLAN), {**FILES, "app.py": "while True: pass"}
    )
    assert startup.check(*args, timeout=4).outcome == "timeout"
    remaining = subprocess.check_output(
        ["docker", "ps", "-aq", "--filter", "name=harness-" + token.hex], timeout=10
    )
    assert not remaining.strip()
