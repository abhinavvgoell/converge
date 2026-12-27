import asyncio
import json
import os
import time
from copy import deepcopy

import httpx
import pytest

from backend.adapters import RunError
from backend.drafts import file_guide
from backend.ideas import Design
from backend.main import app
from backend.source_tree import (
    FILE_LIMIT,
    Create,
    Edit,
    ListFiles,
    Read,
    Search,
    Tree,
    decode,
)
from backend.store import Conflict
from backend.tests.test_connections import KEY, session
from backend.tests.test_ideas import PLAN

APPROVAL = {"provider": "ollama", "model": "qwen2.5-coder:3b", "approved": True}


def tree():
    data = deepcopy(PLAN)
    data["tasks"][1]["files"] += ["static/main.js"]
    return Tree(Design.model_validate(data))


@pytest.mark.parametrize(
    "tool",
    [
        {"tool": "symlink", "path": "app.py", "target": "other"},
        {"tool": "read", "path": "../app.py"},
        {"tool": "create", "path": "C:/app.py", "content": "bad"},
        {"tool": "read", "path": "/app.py"},
        {"tool": "edit", "path": "a\\b.py", "before": "x", "after": "y"},
        {"tool": "create", "path": "app.py", "content": "bad", "mode": "link"},
        {"tool": "command", "command": "run"},
    ],
)
def test_reject_invalid_tools(tool):
    with pytest.raises(RunError):
        decode(json.dumps(tool), "app.py")


def test_isolation_and_tools(tmp_path):
    t = tree()
    target = "static/index.html"
    js = "static/main.js"
    # Even a real host name matching a planned path cannot become a read.
    (tmp_path / "app.py").write_text("private")
    with pytest.raises(RunError):
        t.apply(Read(tool="read", path="app.py"), "app.py")
    t.apply(Create(tool="create", path="app.py", content="abc"), "app.py")
    assert t.apply(Read(tool="read", path="app.py", offset=1), target) == "bc"
    assert t.apply(Search(tool="search", query="abc"), target) == "app.py:1 abc"
    assert json.loads(t.apply(ListFiles(tool="list"), target)) == ["app.py"]
    for action in [
        Read(tool="read", path="other.py"),
        Edit(tool="edit", path="app.py", before="abc", after="bad"),
        Create(tool="create", path=js, content="x"),
        Create(tool="create", path=target, content=" "),
        Create(tool="create", path=target, content="a\\b\x00"),
        Create(tool="create", path=target, content="ø" * FILE_LIMIT),
    ]:
        with pytest.raises(RunError):
            t.apply(action, target)
    t.apply(decode("```html\n<p>hi</p>\n```", target), target)
    edit = Edit(tool="edit", path=target, before="hi", after="updated")
    t.apply(edit, js)
    for before, after in [
        ("p", "no"),
        ("missing", "no"),
        ("updated", "x" * FILE_LIMIT),
    ]:
        with pytest.raises(RunError):
            t.apply(Edit(tool="edit", path=target, before=before, after=after), js)
    with pytest.raises(RunError):
        t.snapshot()
    t.apply(Create(tool="create", path=js, content="const x = 1"), js)
    assert t.snapshot()[target] == "<p>updated</p>\n"
    assert (tmp_path / "app.py").read_text() == "private"
    with pytest.raises(RunError):
        tree().snapshot()


def test_file_guidance():
    paths = ["schema.sql", "app.py", "static/index.html", "styles/ui.css", "web.js"]
    guide = file_guide("app.py", paths)
    assert '@app.get("/")' in guide and 'FileResponse("static/index.html")' in guide
    assert '@app.get("/styles/ui.css")' in guide
    assert "executescript" in guide and 'FileResponse("schema.sql")' not in guide
    assert "from fastapi.responses import FileResponse" in guide
    assert "GET / serving static/index.html" in guide
    assert "GET / serving index.html" in file_guide("app.py", ["app.py", "index.html"])
    assert "Browser JavaScript only" in file_guide("web.js", paths)
    assert "CSS only" in file_guide("styles/ui.css", paths)
    for path in ("app.py", "static/index.html", "web.js"):
        assert "accepts a JSON object" in file_guide(path, paths)


@pytest.mark.parametrize(
    "assets",
    [[], ["static/site.js"], ["web/style.css"], ["ui.js", "data.js", "app.css"]],
)
def test_html_guide_uses_only_approved_assets(assets):
    guide = file_guide("index.html", ["app.py", "index.html", *assets])
    assert "exact requested label" in guide
    assert "Number()" in guide
    assert ("inline <script>" in guide) == (
        not any(path.endswith(".js") for path in assets)
    )
    assert ("inline <style>" in guide) == (
        not any(path.endswith(".css") for path in assets)
    )
    for path in assets:
        assert "/" + path in guide


def test_topological_order_and_read_boundaries():
    plan = deepcopy(PLAN)
    plan["tasks"].reverse()
    t = Tree(Design.model_validate(plan))
    assert list(t.owners) == ["app.py", "static/index.html"]
    t.apply(
        Create(tool="create", path="app.py", content="x" * 3000 + "\nneedle\n" * 20),
        "app.py",
    )
    target = "static/index.html"
    assert len(t.apply(Read(tool="read", path="app.py"), target)) == 2400
    assert (
        len(t.apply(Search(tool="search", query="needle"), target).splitlines()) == 10
    )
    assert decode('```json\n{"tool":"list"}\n```', "settings.json").tool == "create"


def test_limits():
    plan = deepcopy(PLAN)
    plan["tasks"][1]["files"] = ["index.html", "a.js", "b.js", "c.js"]
    t = Tree(Design.model_validate(plan))
    for path in list(t.owners)[:4]:
        t.apply(Create(tool="create", path=path, content="x" * FILE_LIMIT), path)
    with pytest.raises(RunError):
        t.apply(Create(tool="create", path="c.js", content="y"), "c.js")
    for i in range(2):
        plan["tasks"].append(
            {
                "role": "frontend",
                "id": "extra" + str(i),
                "files": [f"x{i}{n}.js" for n in range(5)],
                "depends_on": [],
                "description": "More",
            }
        )
    with pytest.raises(RunError):
        Tree(Design.model_validate(plan))
    for text in ["explanation only", "```py\nabc", "```py\nx\n```\n```py\ny\n```"]:
        with pytest.raises(RunError):
            decode(text, "app.py")


def setup(client, monkeypatch, respond):
    async def fake(adapter, prompt, message, history, **kw):
        if not kw.get("source"):
            return '{"ok":true}', None
        return await respond(json.loads(message)), None

    monkeypatch.setattr("backend.adapters.Ollama.request", fake)
    idea = app.state.store.add_idea({"brief": "Book seats", "plan": PLAN})
    return "/ideas/" + idea["id"] + "/drafts", session(client)


def wait_for(client, key, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        draft = client.get("/drafts/" + key).raise_for_status().json()
        if draft["status"] != "generating":
            return draft
        time.sleep(0.05)
    pytest.fail("Draft still running")


@pytest.mark.parametrize(
    "provider", ["openai", "anthropic", "gemini", "deepseek", "ollama"]
)
def test_draft_transport(client, monkeypatch, provider):
    """Use the real adapter for the JSON probe and fenced source, including truncation."""
    seen = []
    truncated = False

    def respond(request):
        body = json.loads(request.content)
        assert KEY not in str(body)
        if not seen:
            text = '{"ok":true}'
            seen.append("probe")
        else:
            assert "format" not in body and "response_format" not in body
            context = json.loads(body["messages"][-1]["content"])
            name = context["requested_file"]
            seen.append(name)
            text = (
                "```py\nx = 1\n```" if name == "app.py" else "```html\n<h1>Hi</h1>\n```"
            )
        if provider == "anthropic":
            data = {
                "stop_reason": "max_tokens" if truncated else "end_turn",
                "content": [{"type": "text", "text": text}],
            }
        elif provider == "ollama":
            data = {
                "done": True,
                "done_reason": "length" if truncated else "stop",
                "message": {"content": text},
            }
        else:
            data = {
                "choices": [
                    {
                        "finish_reason": "length" if truncated else "stop",
                        "message": {"content": text},
                    }
                ]
            }
        return httpx.Response(200, json=data)

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(respond), **kw),
    )
    selection = {"provider": provider, "model": "test"}
    headers = session(client, **selection, api_key="" if provider == "ollama" else KEY)
    idea = app.state.store.add_idea({"brief": "Book seats", "plan": PLAN})
    path = "/ideas/" + idea["id"] + "/drafts"
    for truncated in (False, True):
        result = client.post(
            path, headers=headers, json={**selection, "approved": True}
        )
        draft = wait_for(client, result.raise_for_status().json()["id"])
        if truncated:
            assert draft["status"] == "failed" and draft["source"] is None
        else:
            assert draft["status"] == "generated"
            assert draft["source"]["static/index.html"] == "<h1>Hi</h1>\n"
    assert seen == ["probe", "app.py", "static/index.html", "app.py"]
    assert KEY.encode() not in app.state.store.path.read_bytes()


def test_missing_approved_file_returns_feedback(client, monkeypatch):
    async def respond(ctx):
        if ctx["requested_file"] == "app.py":
            if not ctx["tool_result"]:
                return '{"tool":"read","path":"static/index.html"}'
            assert "unavailable" in ctx["tool_result"]
            assert ctx["previous_excerpts"] == {}
            return "```py\nx = 1\n```"
        return "```html\n<h1>Hello</h1>\n```"

    path, headers = setup(client, monkeypatch, respond)
    result = client.post(path, headers=headers, json=APPROVAL)
    draft = wait_for(client, result.json()["id"])
    assert draft["status"] == "generated" and draft["calls"] == 3
    assert draft["tools"] == ["read", "create", "create"]


def test_generation(client, monkeypatch):
    async def respond(ctx):
        if ctx["requested_file"] == "app.py":
            return "```python\nfrom fastapi import FastAPI\napp = FastAPI()\n```"
        if not ctx["tool_result"]:
            return '{"tool":"read","path":"app.py"}'
        assert "FastAPI" in ctx["tool_result"]
        return "```html\n<h1>Bookings</h1>\n```"

    path, headers = setup(client, monkeypatch, respond)
    for data in [
        {"approved": False},
        {"approved": 1},
        {"files": ["x"]},
        {"provider": "fixture"},
    ]:
        assert (
            client.post(path, headers=headers, json={**APPROVAL, **data}).status_code
            == 422
        )
    assert client.post(path, json=APPROVAL).status_code == 422
    assert (
        client.post(
            path, headers=headers, json={**APPROVAL, "model": "other"}
        ).status_code
        == 409
    )
    result = client.post(path, headers=headers, json=APPROVAL)
    assert result.status_code == 202
    draft = wait_for(client, result.json()["id"])
    assert draft["status"] == "generated" and draft["calls"] == 3
    assert (
        headers["X-Converge-Session"].encode() not in app.state.store.path.read_bytes()
    )
    assert draft["tools"] == ["create", "read", "create"]
    assert set(draft["source"]) == {"app.py", "static/index.html"}
    assert client.get(path).json()[0]["id"] == draft["id"]
    assert "source" not in client.get(path).json()[0]
    assert client.get("/runs").json() == []
    assert (
        client.get("/runs/" + draft["id"] + "/artifacts/source.zip").status_code == 404
    )


@pytest.mark.parametrize("failure", ["loop", "unsafe", "error"])
def test_failed_draft(client, monkeypatch, failure):
    async def respond(ctx):
        if ctx["requested_file"] == "app.py":
            return "```py\nx=1\n```"
        if failure == "error":
            raise RuntimeError("SECRET")
        if failure == "unsafe":
            return '{"tool":"create","path":"private.py","content":"x"}'
        return '{"tool":"list"}'

    path, headers = setup(client, monkeypatch, respond)
    key = client.post(path, headers=headers, json=APPROVAL).json()["id"]
    draft = wait_for(client, key)
    assert draft["status"] == "failed" and draft["source"] is None
    assert "SECRET" not in str(draft)
    if failure == "loop":
        assert draft["calls"] == draft["limit"] == 6


def test_cancel_interrupt(client, monkeypatch):
    async def respond(ctx):
        await asyncio.sleep(60)

    path, headers = setup(client, monkeypatch, respond)
    key = client.post(path, headers=headers, json=APPROVAL).json()["id"]
    assert client.post(path, headers=headers, json=APPROVAL).status_code == 409
    assert client.post("/drafts/" + key + "/cancel").json()["status"] == "cancelled"
    store = app.state.store
    with pytest.raises(Conflict):
        store.save_draft(key, {"status": "generated"}, {"app.py": "old"})
    other = store.create_draft(path.split("/")[2], {"status": "generating"})
    store.interrupt_drafts()
    assert (
        store.draft(other)["status"] == "interrupted"
        and store.draft(other)["source"] is None
    )


@pytest.mark.skipif(
    os.getenv("TEST_DRAFT") != "1", reason="Opt into local source generation"
)
def test_live_draft(client):
    headers = session(client)
    idea = app.state.store.add_idea(
        {
            "brief": "Build a pottery class seat reservation app with a capacity limit and a list of available classes. Use one HTML file with embedded CSS and JS. No login.",
            "plan": PLAN,
        }
    )
    response = client.post(
        "/ideas/" + idea["id"] + "/drafts", headers=headers, json=APPROVAL
    ).raise_for_status()
    draft = wait_for(client, response.json()["id"], 1210)
    assert draft["status"] == "generated", draft.get("error")
    assert "FastAPI" in draft["source"]["app.py"]
    assert "<html" in draft["source"]["static/index.html"].lower()


@pytest.mark.skipif(
    os.getenv("TEST_INLINE") != "1" or os.getenv("TEST_BROWSER") != "1",
    reason="Opt into generation and browser checks for an inline page",
)
def test_inline_generation_with_local_model(client):
    from backend.acceptance import evaluate
    from backend.tests.test_workflows import CALC, DOUBLE
    from backend.workflows import Workflow

    brief = "Build a small number doubling tool in FastAPI and one self-contained HTML page."
    contract = "POST /double accepts JSON with number n and returns HTTP 200 with JSON field value equal to twice n."
    interaction = "Label the input Amount, use a Calculate button and show the API result on the page."
    data = CALC.model_dump()
    data.update(
        title="Double a number",
        summary=brief,
        features=[contract, interaction],
        entities=["n (number)", "value (number)"],
        assumptions=[],
        acceptance=[contract + " " + interaction],
    )
    data["tasks"][0].update(description="Serve static/index.html on GET /. " + contract)
    data["tasks"][1].update(
        description="Implement the page with inline JavaScript. " + interaction,
        depends_on=[],
    )
    plan = Design.model_validate(data)
    workflow = Workflow.model_validate(DOUBLE)
    workflow.validate_plan(plan)
    idea = app.state.store.add_idea({"brief": brief, "plan": plan.model_dump()})
    result = client.post(
        "/ideas/" + idea["id"] + "/drafts",
        headers=session(client),
        json={**APPROVAL, "mode": "parallel"},
    ).raise_for_status()
    draft = wait_for(client, result.json()["id"], 1210)
    assert draft["status"] == "generated", draft.get("error")
    html = draft["source"]["static/index.html"].lower()
    assert "<script" in html and "fetch(" in html
    assert asyncio.run(evaluate(plan, draft["source"], workflow)) == 0
