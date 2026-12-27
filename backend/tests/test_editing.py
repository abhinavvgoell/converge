import json

import pytest

from backend import verification
from backend.adapters import Live, RunError
from backend.editing import related_source
from backend.main import app
from backend.source_tree import Tree
from backend.tests.test_acceptance import CASE, PAGE
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL
from backend.tests.test_releases import EDITED, TARGET, run_edit, seed
from backend.tests.test_routing import configure
from scripts.paired_edits import FILES, HELPERS, PLAN

CANDIDATES = [
    {"provider": "live", "model": "primary"},
    {"provider": "messages", "model": "secondary"},
]
PRICES = {"context_tokens": 8192, "input_rate": 1, "output_rate": 2}


def options(parent):
    return {
        "approved": True,
        "provider": "auto",
        "model": "auto",
        "parent": parent,
        "candidates": CANDIDATES,
        "context_mode": "retrieval",
        "retrieval_budget": 384,
        "target": TARGET,
        "instruction": "Show the latestReading using observations",
    }


def test_release_scope_and_ranges():
    config = options("a" * 32)
    files = {**FILES, "hidden.py": "def latestReading(): raise Exception('unrelated')"}
    log = {}
    related = related_source(Tree(PLAN), files, config, [], log)
    assert "latestReading" in related and "unrelated" not in related
    assert log["source_bytes"] == len(related.encode()) <= 384
    assert log["ranges"][0] == {"path": HELPERS, "start": 1, "end": 6}
    assert log["target_bytes"] == len(FILES[TARGET].encode())
    assert "function" not in json.dumps(log)
    config["context_mode"] = "full"
    full = related_source(Tree(PLAN), files, config, [], {})
    assert (
        "unrelated" not in full and FILES[TARGET] not in full and FILES[HELPERS] in full
    )
    assert len(full) > len(related)
    files[HELPERS] = "function updatedMetric() {}"
    assert "latestReading" not in related_source(Tree(PLAN), files, config, [], {})
    files[HELPERS] = "x" * 32768
    with pytest.raises(RunError):
        related_source(Tree(PLAN), files, config, [], {})


@pytest.fixture
def edits(monkeypatch):
    calls = []

    async def respond(self, prompt, message, history, **kw):
        if kw.get("schema"):
            calls.append(("design", self.model))
            return CASE.model_dump_json(), None
        if kw.get("source"):
            calls.append(("edit", self.model))
            assert "static HTML" in prompt and "textContent" in prompt
            assert json.loads(message)["current_source"] == PAGE
            return json.dumps({"tool": "create", "path": TARGET, "content": EDITED}), {
                "prompt_tokens": 130,
                "completion_tokens": 14,
                "private": "NEVER SAVE",
            }
        return '{"ok":true}', None

    async def passed(*args, **kwargs):
        return 0

    monkeypatch.setattr(Live, "request", respond)
    monkeypatch.setattr(verification, "evaluate", passed)
    configure(
        monkeypatch,
        {**PRICES, "strengths": {"frontend": 50, "general": 95}},
        {**PRICES, "strengths": {"frontend": 95, "general": 50}},
    )
    return calls


def test_pinned_roles_reservations_and_usage(client, edits):
    path, parent = seed(app.state.store, saved=False)
    row = run_edit(client, path, {}, dict(options(parent), max_cost_microusd=100))
    assert row["status"] == "verified", row
    assert edits == [("design", "primary"), ("edit", "secondary")]
    design, edit = row["usage"]
    assert design["estimated_microusd"] is None and design["completion_tokens"] is None
    assert (
        design["remaining_after"]
        == 100 - design["reserved_microusd"]
        == edit["remaining_before"]
    )
    assert edit["estimated_microusd"] == 1
    assert (
        edit["reserved_microusd"] == (edit["input_allowance"] + 2 * 3072 + 999) // 1000
    )
    assert edit["tag"] == "frontend" and edit["output_limit"] == 3072
    assert "NEVER SAVE" not in json.dumps(row)
    assert row["context"]["parent"] == parent
    assert row["context"]["source_bytes"] <= 384


def test_budget_shared_between_design_and_edit(client, edits):
    path, parent = seed(app.state.store, saved=False)
    result = run_edit(client, path, {}, dict(options(parent), max_cost_microusd=10))
    assert result["status"] == "failed"
    assert edits == [("design", "primary")]
    assert result["usage"][1]["status"] == "blocked" and "budget" in result["stage"]
    assert client.get(path + "/release").json()["id"] == parent


def test_explicit_pool_does_not_expand(client, edits):
    path, parent = seed(app.state.store)
    row = run_edit(client, path, {}, dict(options(parent), candidates=CANDIDATES[:1]))
    assert row["status"] == "verified" and edits == [("edit", "primary")]


@pytest.mark.parametrize(
    "rates,reason",
    [
        ({"context_tokens": 8192}, "missing rates"),
        ({**PRICES, "context_tokens": 3072}, "context too small"),
        (PRICES, "exceeds budget"),
    ],
)
def test_block_before_fixed_request(client, monkeypatch, edits, rates, reason):
    configure(monkeypatch, rates, PRICES)
    path, parent = seed(app.state.store)
    row = run_edit(
        client,
        path,
        {},
        {**options(parent), **CANDIDATES[0], "candidates": [], "max_cost_microusd": 0},
    )
    assert row["status"] == "failed" and reason in row["stage"]
    assert not edits and row["usage"][0]["status"] == "blocked"


def test_missing_price_is_unknown(client, monkeypatch, edits):
    configure(monkeypatch, {"context_tokens": 8192}, PRICES)
    path, parent = seed(app.state.store)
    row = run_edit(client, path, {}, dict(options(parent), candidates=CANDIDATES[:1]))
    assert row["status"] == "verified"
    assert row["usage"][0]["estimated_microusd"] is None
    assert row["usage"][0]["reserved_microusd"] is None


def test_opt_in_and_stale_selection(client, edits):
    path, parent = seed(app.state.store)
    headers = session(client)
    config = options(parent)
    for changes, status in [
        ({"candidates": []}, 422),
        ({"candidates": CANDIDATES * 2}, 422),
        ({"candidates": [{"provider": "ollama", "model": APPROVAL["model"]}]}, 422),
        ({"candidates": [{"provider": "live", "model": "outdated"}]}, 409),
        ({"retrieval_budget": 4097}, 422),
        ({"max_cost_microusd": -1}, 422),
        ({"max_cost_microusd": False}, 422),
        ({"context_mode": "custom"}, 422),
        ({"provider": "live"}, 422),
    ]:
        response = client.post(
            path + "/edits", headers=headers, json={**config, **changes}
        )
        assert response.status_code == status
    assert not edits
    headers = session(client, auto=True)
    config["candidates"] = [{"provider": "ollama", "model": APPROVAL["model"]}]
    row = run_edit(client, path, headers, dict(config, max_cost_microusd=0))
    assert row["status"] == "verified" and row["usage"][0]["estimated_microusd"] == 0


def test_failed_dispatch_keeps_reservation(client, monkeypatch, edits):
    path, parent = seed(app.state.store)

    async def broken(*args, **kwargs):
        raise RunError("Model unavailable")

    monkeypatch.setattr(Live, "request", broken)
    row = run_edit(client, path, {}, dict(options(parent), max_cost_microusd=100))
    assert row["status"] == "failed"
    entry = row["usage"][0]
    assert entry["status"] == "failed"
    assert entry["remaining_after"] < 100 and entry["prompt_tokens"] is None


@pytest.mark.parametrize("cap,winner", [(None, "secondary"), (20, "primary")])
def test_price_changes_automatic_choice(client, monkeypatch, edits, cap, winner):
    configure(
        monkeypatch,
        {**PRICES, "strengths": {"frontend": 40}},
        {**PRICES, "output_rate": 100, "strengths": {"frontend": 90}},
    )
    path, parent = seed(app.state.store)
    row = run_edit(client, path, {}, dict(options(parent), max_cost_microusd=cap))
    assert row["status"] == "verified" and edits == [("edit", winner)]
    assert row["usage"][0]["model"] == winner


def test_release_search_uses_branch_and_rebuilds_index():
    config = dict(options("b" * 32), instruction="Extend it please")
    files = FILES.copy()
    log = {}
    history = [{"instruction": "Use latestReading", "target": TARGET}]
    text = related_source(Tree(PLAN), files, config, history, log)
    assert "latestReading" in text and log["ranges"][0]["path"] == HELPERS
    files[HELPERS] = "function differentMetric() {}"
    assert "latestReading" not in related_source(Tree(PLAN), files, config, history, {})
    assert related_source(Tree(PLAN), FILES, config, [], {}) == ""
