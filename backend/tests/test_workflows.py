import asyncio
import json
from copy import deepcopy

import pytest

from backend.acceptance import evaluate
from backend.adapters import RunError
from backend.ideas import Design
from backend.tests.test_acceptance import BROWSER, SPEC
from backend.workflows import Workflow, derive_workflow, select_suite

SEED = Design.model_validate(
    {
        **SPEC,
        "features": ["Borrow and return packets"],
        "entities": ["Packet(id, stock)"],
        "endpoints": ["GET /packets", "POST /loans", "POST /returns"],
        "acceptance": [
            "Borrow the last packet, then reject a second loan with HTTP 409",
            "Return that packet",
            "Stock recovers to one",
        ],
    }
)
LOAN = {
    "steps": [
        {
            "criterion": 1,
            "method": "GET",
            "path": "/packets",
            "status": 200,
            "expect": {"0.stock": 1},
        },
        {
            "criterion": 1,
            "method": "POST",
            "path": "/loans",
            "body": {"packet_id": "$1.0.id"},
            "status": 200,
        },
        {
            "criterion": 1,
            "method": "POST",
            "path": "/loans",
            "body": {"packet_id": "$1.0.id"},
            "status": 409,
        },
        {
            "criterion": 2,
            "method": "POST",
            "path": "/returns",
            "body": {"packet_id": "$1.0.id"},
            "status": 200,
        },
        {
            "criterion": 3,
            "method": "GET",
            "path": "/packets",
            "status": 200,
            "expect": {"0.stock": 1},
        },
    ],
    "browser": [{"action": "see", "text": "Stock 1"}],
}
API = """from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
app=FastAPI()
stock=Path('stock')
if not stock.exists(): stock.write_text('1')
@app.get('/')
def home(): return FileResponse('static/index.html')
@app.get('/packets')
def packets(): return [{'id':71,'stock':int(stock.read_text())}]
@app.post('/loans')
def loan(body:dict):
    if body['packet_id']!=71: raise HTTPException(404)
    if stock.read_text()=='0': raise HTTPException(409)
    stock.write_text('0')
    return {'ok':True}
@app.post('/returns')
def give_back(body:dict):
    if body['packet_id']!=71: raise HTTPException(404)
    stock.write_text('1')
    return {'ok':True}
"""
PAGE = """<p></p><script>fetch('/packets').then(r=>r.json()).then(p=>document.querySelector('p').textContent='Stock '+p[0].stock)</script>"""

CALC = Design.model_validate(
    {
        **SPEC,
        "endpoints": ["POST /double"],
        "acceptance": ["Double the supplied number"],
    }
)
DOUBLE = {
    "steps": [
        {
            "criterion": 1,
            "method": "POST",
            "path": "/double",
            "body": {"n": 13},
            "status": 200,
            "expect": {"value": 26},
        }
    ],
    "browser": [
        {"action": "fill", "target": "Amount", "text": "21"},
        {"action": "click", "target": "Calculate"},
        {"action": "see", "text": "42"},
    ],
}
CALC_API = """from fastapi import FastAPI
from fastapi.responses import FileResponse
app=FastAPI()
@app.get('/')
def index(): return FileResponse('static/index.html')
@app.post('/double')
def double(body:dict): return {'value':body['n']*2}
"""
CALC_PAGE = """<label>Amount<input></label><button>Calculate</button><output></output>
<script>document.querySelector('button').onclick=async()=>{
const res=await fetch('/double',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({n:+document.querySelector('input').value})});
document.querySelector('output').textContent=(await res.json()).value;
};</script>"""


def test_auto_and_frozen_plan():
    assert select_suite(SEED, "auto") == "plan"
    assert select_suite(CALC, "auto") == "plan"
    assert select_suite(Design.model_validate(SPEC), "auto") == "records"
    assert select_suite(Design.model_validate(SPEC), "plan") == "plan"

    class Designer:
        async def request(self, prompt, message, history, **kwargs):
            assert "source" not in json.loads(message) and "tasks" not in json.loads(
                message
            )
            return json.dumps(LOAN), None

    case = asyncio.run(derive_workflow(Designer(), "Seed library", SEED))
    assert case.steps[2].status == 409
    with pytest.raises(RunError):
        asyncio.run(derive_workflow(Designer(), "Double", CALC))


@pytest.mark.parametrize(
    "changes",
    [
        {"path": "https://example.com"},
        {"path": "//example.org"},
        {"path": "/../x"},
        {"path": "/undeclared"},
        {"method": "TRACE"},
        {"method": "POST"},
        {"body": {"x": "$4.id"}},
        {"query": {"q": "$3.id"}},
        {"status": 500},
        {"command": "danger"},
        {"criterion": 0},
        {"expect": {"0.stock": {"nested": 1}}},
    ],
)
def test_reject_invalid_workflow(changes):
    data = deepcopy(LOAN)
    data["steps"][0].update(changes)
    with pytest.raises(ValueError):
        Workflow.model_validate(data).validate_plan(SEED)


def test_reject_unsupported_route_and_passive_calculator():
    expanded = CALC.model_copy(
        update={"endpoints": ["POST /double", "OPTIONS /health"]}
    )
    with pytest.raises(ValueError, match="Undeclared route"):
        Workflow.model_validate(DOUBLE).validate_plan(expanded)
    passive = {**DOUBLE, "browser": [{"action": "see", "text": "Calculator"}]}
    with pytest.raises(ValueError, match="Exercise a control"):
        Workflow.model_validate(passive).validate_plan(CALC)


def test_coverage_and_observations():
    for change in ["skip", "empty", "status", "script", "weak", "unused"]:
        data = deepcopy(LOAN)
        if change == "skip":
            data["steps"].pop()
        if change == "empty":
            for step in data["steps"]:
                step["expect"] = {}
        if change == "status":
            data["steps"][2]["status"] = 400
        if change == "script":
            data["browser"] = [{"action": "eval", "text": "test"}]
        if change == "weak":
            data["browser"] = [{"action": "click", "target": "Test"}]
        if change == "unused":
            data["steps"][3]["path"] = "/loans"
        with pytest.raises(ValueError):
            Workflow.model_validate(data).validate_plan(SEED)


@BROWSER
@pytest.mark.parametrize(
    "broken,expected", [("none", 0), ("conflict", 62), ("stock", 64), ("screen", 80)]
)
def test_seed_workflow(broken, expected):
    workflow = Workflow.model_validate(LOAN)
    workflow.validate_plan(SEED)
    source = API
    if broken == "conflict":
        source = source.replace("HTTPException(409)", "HTTPException(400)")
    if broken == "stock":
        source = source.replace(
            "    stock.write_text('1')", "    stock.write_text('0')"
        )
    html = PAGE if broken != "screen" else "<p>Unavailable</p>"
    assert (
        asyncio.run(
            evaluate(SEED, {"app.py": source, "static/index.html": html}, workflow)
        )
        == expected
    )


@BROWSER
@pytest.mark.parametrize(
    "broken,expected",
    [
        ("none", 0),
        ("api", 60),
        ("ui", 82),
        ("fraction", 82),
        ("sign", 82),
        ("colon", 0),
        ("other_label", 80),
        ("ambiguous", 80),
        ("prefer_id", 0),
    ],
)
def test_calculator_workflow(broken, expected):
    workflow = Workflow.model_validate(DOUBLE)
    workflow.validate_plan(CALC)
    files = {
        "app.py": CALC_API.replace("*2", "*3") if broken == "api" else CALC_API,
        "static/index.html": CALC_PAGE.replace(".value;", ".wrong;")
        if broken == "ui"
        else CALC_PAGE,
    }
    if broken == "colon":
        files["static/index.html"] = CALC_PAGE.replace("Amount", "Amount:")
    if broken == "other_label":
        files["static/index.html"] = CALC_PAGE.replace("Amount", "Total amount:")
    if broken == "ambiguous":
        files["static/index.html"] = (
            CALC_PAGE.replace("Amount", "Amount:") + "<label>Amount:<input></label>"
        )
    if broken == "prefer_id":
        files["static/index.html"] = (
            CALC_PAGE.replace("Amount<input", 'Value<input id="Amount"')
            + "<label>Amount:<input></label>"
        )
    if broken == "sign":
        files["static/index.html"] = CALC_PAGE.replace(".value;", ".value * -1;")
    if broken == "fraction":
        files["static/index.html"] = CALC_PAGE.replace(".value;", ".value+0.5;")
    assert asyncio.run(evaluate(CALC, files, workflow)) == expected
