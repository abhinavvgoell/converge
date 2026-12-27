import asyncio
import json
import os
from copy import deepcopy

import pytest
from pydantic import ValidationError

from backend.acceptance import Scenario, derive, evaluate
from backend.adapters import RunError
from backend.ideas import Design
from backend.tests.test_ideas import PLAN

DATA = {
    "create_path": "/observations",
    "list_path": "/observations",
    "display": "value",
    "reject": "negative",
    "fields": [{"name": "value", "kind": "number", "first": "37", "second": "58"}],
}
SPEC = {
    **PLAN,
    "endpoints": ["POST /observations", "GET /observations"],
    "entities": ["Observation(id,value)"],
    "acceptance": [
        "Create observations",
        "Show saved values",
        "Reject negative values",
    ],
}
MODEL = Design.model_validate(SPEC)
CASE = Scenario.model_validate(DATA)
BROWSER = pytest.mark.skipif(
    os.getenv("TEST_BROWSER") != "1", reason="Requires browser sandbox"
)
PYTHON = """import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
app=FastAPI()
class Reading(BaseModel):
    value:float
with sqlite3.connect("db") as db:
    db.execute("CREATE TABLE IF NOT EXISTS entries(value real)")

@app.get("/")
def page():
    return FileResponse("static/index.html")

@app.get("/observations")
def rows():
    with sqlite3.connect("db") as db:
        return [{"value":v} for v, in db.execute("select value from entries")]

@app.post("/observations")
def add(r:Reading):
    if r.value<0: raise HTTPException(400)
    with sqlite3.connect("db") as db:
        db.execute("insert into entries values(?)",(r.value,))
    return r
"""
PAGE = """<!doctype html><form><input name="value"><button>Add</button></form><ul></ul>
<script>
async function load(){
 const rows=await (await fetch('/observations')).json();
 document.querySelector('ul').textContent=rows.map(r=>r.value).join(' ');
}
document.querySelector('form').onsubmit=async e=>{
 e.preventDefault();
 await fetch('/observations',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({value:Number(document.querySelector('input').value)})});
 await load()
}
load();
</script>"""
GOOD = {"app.py": PYTHON, "static/index.html": PAGE}
BAD = {**GOOD, "app.py": PYTHON.replace("r.value<0", "False")}


@pytest.mark.parametrize(
    "change",
    [
        {"list_path": "//external.org"},
        {"create_path": "/../test"},
        {"command": "run"},
        {"display": "not_a_field"},
        {"fields": [{**DATA["fields"][0], "second": "37"}]},
        {"fields": [{**DATA["fields"][0], "first": "nan"}]},
    ],
)
def test_invalid_data(change):
    with pytest.raises(ValidationError):
        Scenario.model_validate({**DATA, **change})


def test_requirement_only():
    class Designer:
        async def request(self, prompt, message, history, **kwargs):
            context = json.loads(message)
            assert context["acceptance"] in (SPEC["acceptance"], PLAN["acceptance"])
            assert "tasks" not in context and "source" not in context
            return json.dumps(DATA), {}

    assert asyncio.run(derive(Designer(), "Record values", MODEL)) == CASE
    with pytest.raises(RunError):
        asyncio.run(derive(Designer(), "Other project", Design.model_validate(PLAN)))


@BROWSER
@pytest.mark.parametrize(
    ("files", "code"),
    [
        (GOOD, 0),
        (BAD, 41),
        ({**GOOD, "static/index.html": PAGE.replace("r=>r.value", "r=>-r.value")}, 44),
        (
            {
                **GOOD,
                "static/index.html": PAGE.replace(
                    "r=>r.value",
                    "r=>r.value + (performance.getEntriesByType('navigation')[0].type==='reload'?' kg':' mm')",
                ),
            },
            51,
        ),
        (
            {
                **GOOD,
                "app.py": PYTHON.replace(
                    'return [{"value":v} for v, in db.execute("select value from entries")]',
                    'return {"records":db.execute("select value from entries").fetchall()}',
                ),
            },
            48,
        ),
        ({**GOOD, "static/index.html": PAGE.replace("load();", "")}, 44),
        ({**GOOD, "static/index.html": PAGE + "<button>Delete</button>"}, 46),
        (
            {
                **GOOD,
                "app.py": PYTHON.replace(
                    'db.execute("CREATE',
                    'db.execute("DROP TABLE IF EXISTS entries")\n    db.execute("CREATE',
                ),
            },
            43,
        ),
    ],
)
def test_real_browser(files, code):
    assert asyncio.run(evaluate(MODEL, deepcopy(files), CASE)) == code
