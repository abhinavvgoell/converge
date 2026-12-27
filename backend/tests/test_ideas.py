import json
import os
from copy import deepcopy

import pytest
from pydantic import ValidationError

from backend.ideas import Design
from backend.main import app
from backend.store import Store
from backend.tests.test_connections import session

PLAN = {
    "title": "Workshop",
    "summary": "Reserve a seat for a class",
    "features": ["Browse sessions", "Book a seat"],
    "assumptions": ["One operator"],
    "entities": ["Session(id, capacity)"],
    "endpoints": ["GET /sessions lists classes"],
    "tasks": [
        {
            "id": "service",
            "role": "backend",
            "description": "Validate capacity",
            "files": ["app.py"],
            "depends_on": [],
        },
        {
            "id": "screen",
            "role": "frontend",
            "description": "Render availability",
            "files": ["static/index.html"],
            "depends_on": ["service"],
        },
    ],
    "acceptance": ["Reject reservations past capacity"],
}
BRIEF = {
    "brief": "Plan a pottery class booking system with a capacity limit.",
    "provider": "ollama",
}


@pytest.mark.parametrize(
    "change",
    [
        {"id": "service"},
        {"depends_on": ["screen"]},
        {"depends_on": ["unknown"]},
        {"files": ["../x.html"]},
        {"files": ["C:/index.html"]},
        {"files": [".git/hooks/index.html"]},
        {"files": ["nul.html"]},
        {"files": ["APP.py", "index.html"]},
        {"files": ["a.html", "a.html"]},
        {"files": ["readme.exe", "test.html"]},
        {"files": ["a.js"]},
        {"files": []},
        {"role": "backend"},
        {"depends_on": ["service", "service"]},
        {"command": "execute"},
    ],
)
def test_invalid_assignment(change):
    data = deepcopy(PLAN)
    data["tasks"][1].update(change)
    with pytest.raises(ValidationError):
        Design.model_validate(data)


def test_revisions_and_failure(client, monkeypatch):
    compact = {k: v for k, v in PLAN.items() if k != "tasks"}
    compact.update(
        storage="Seat records", service="Check capacity", interface="Seat picker"
    )
    replies = iter(
        [
            '{"ok":true}',
            "bad",
            json.dumps(compact),
            json.dumps({**PLAN, "title": "Studio"}),
            "bad",
            "bad",
        ]
    )

    async def fake(adapter, prompt, message, history, **kw):
        if "schema" in kw:
            assert "pottery" in message and "features" in kw["schema"]["properties"]
        return next(replies), None

    monkeypatch.setattr("backend.adapters.Ollama.request", fake)
    assert client.post("/ideas", json=BRIEF).status_code == 422
    headers = session(client)
    first = client.post("/ideas", json=BRIEF, headers=headers).raise_for_status().json()
    assert (
        first["calls"] == 2
        and first["layout"] == "compact"
        and first["plan"]["tasks"][0]["description"] == "Seat records"
    )
    path = "/ideas/" + first["id"]
    assert client.post("/projects/" + first["id"] + "/runs", json={}).status_code == 404
    revised = {
        **BRIEF,
        "brief": BRIEF["brief"] + " Add a waitlist.",
        "parent": first["id"],
    }
    second = (
        client.post("/ideas", json=revised, headers=headers).raise_for_status().json()
    )
    assert second["parent"] == first["id"] and second["plan"]["title"] == "Studio"
    assert client.post("/ideas", json=revised, headers=headers).status_code == 502
    assert len(client.get("/ideas").json()) == 2
    assert (
        client.get(path).json()
        == first
        == Store(app.state.store.path).idea(first["id"])
    )
    assert client.get("/runs").json() == client.get("/projects").json() == []
    assert (
        client.post(
            "/ideas", json={**BRIEF, "parent": "a" * 32}, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/ideas", json={**BRIEF, "brief": "   "}, headers=headers
        ).status_code
        == 422
    )
    assert (
        next(iter(headers.values())).encode() not in app.state.store.path.read_bytes()
    )


@pytest.mark.skipif(os.getenv("TEST_OLLAMA") != "1", reason="Requires local Qwen")
def test_ollama_idea(client):
    response = client.post("/ideas", json=BRIEF, headers=session(client))
    assert response.status_code == 201, response.text
    data = response.json()
    print(json.dumps(data))
    assert "pottery" in json.dumps(data["plan"]).lower()
    assert client.get("/ideas/" + data["id"]).json() == data
