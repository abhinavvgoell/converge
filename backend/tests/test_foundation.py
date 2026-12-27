import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.provider import FixtureProvider, parse_reply
from backend.sandbox import FILES, CheckFailed, run_checks
from backend.store import Store


def test_fixture_api(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "provider": "fixture"}
        spec = {"title": "Tasks", "goal": "Track tasks"}
        plan = client.post("/fixtures/plan", json=spec).json()
        assert plan["spec"] == spec
        assert plan["tasks"][-1]["depends_on"] == ["backend", "frontend"]
        assert client.post("/fixtures/plan", json=spec).json() == plan
        assert client.post("/fixtures/plan", json={}).status_code == 422
        assert FixtureProvider().calls("backend")[0]["path"] == "app.py"


def test_model_json():
    assert parse_reply('```json\n{"ok":true}\n```') == {"ok": True}
    with pytest.raises(TypeError):
        parse_reply("[]")


def test_atomic_store(tmp_path):
    path = tmp_path / "runs.sqlite"
    store = Store(path)
    run = store.create({"title": "A"})
    other = store.create({"title": "B"})
    with pytest.raises(TypeError):
        store.transition(run, "queued", "running", {"bad": object()})
    store.transition(run, "queued", "running", {"step": 1})
    with pytest.raises(ValueError):
        store.transition(run, "queued", "running", {})
    events = Store(path).events(run)
    assert [e["sequence"] for e in events] == [1, 2]
    assert store.events(run, after=1) == events[1:]
    assert len(store.events(other)) == 1


def test_reject_path_and_size():
    with pytest.raises(ValueError):
        run_checks({"../app.py": "", "index.html": ""})
    with pytest.raises(ValueError):
        run_checks({"app.py": "a" * 524288, "index.html": ""})


docker = pytest.mark.skipif(os.getenv("TEST_DOCKER") != "1", reason="Set TEST_DOCKER=1")


@docker
def test_starter(monkeypatch):
    monkeypatch.setenv("HARNESS_API_KEY", "test-sentinel")
    starter = Path(__file__).resolve().parents[2] / "templates" / "fastapi-web"
    run_checks({name: (starter / name).read_text(encoding="utf-8") for name in FILES})


@docker
def test_sandbox_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        run_checks({"app.py": "while True: pass", "index.html": ""}, timeout=4)


@docker
def test_app_cannot_pass_by_exiting():
    with pytest.raises(CheckFailed, match="startup"):
        run_checks({"app.py": "raise SystemExit(0)", "index.html": "test"})
