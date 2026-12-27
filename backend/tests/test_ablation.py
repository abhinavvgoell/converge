import json

from backend import agent
from scripts.ablation import summarize, trial


def test_failed_trial_stays_in_denominator(client, tmp_path, monkeypatch):
    async def fail(files, **kwargs):
        raise agent.CheckFailed(19)

    monkeypatch.setattr(agent, "verify", fail)
    spec = {"template": "todo", "title": "Tasks", "goal": "Search by title"}
    project = client.post("/projects", json=spec).json()
    row = trial(client, project["id"], "todo", "fixture", "retrieval", tmp_path)
    report = json.loads((tmp_path / "todo-retrieval.json").read_text())
    assert row["status"] == "failed"
    assert "summary" in row["error"]
    assert row["replies"] == 2
    assert 0 < row["source_bytes"] <= 2 * 768
    assert report["usage"]["repairs"] == 0
    assert report["run"]["config"]["mode"] == "parallel"
    passed = {**row, "status": "succeeded", "prompt_tokens": 100}
    summary = summarize([row, passed])["retrieval"]
    assert summary["runs"] == 2 and summary["passed"] == 1
    assert summary["prompt_tokens"] is None
