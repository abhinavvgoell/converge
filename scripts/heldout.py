"""Frozen scheduling and local model comparisons. Project source runs only via the Docker verifier."""

import argparse
import asyncio
import hashlib
import io
import json
import os
import tempfile
import time
import zipfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import verification
from backend.adapters import Ollama
from backend.ideas import Design
from backend.main import app
from backend.orchestration import fingerprint
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL, wait_for
from backend.workflows import Workflow
from scripts.paired_edits import wait

CASES = Path(__file__).resolve().with_name("heldout_cases.json")
MODEL_CASES = CASES.with_name("model_cases.json")
MODELS = ("qwen2.5-coder:3b", "qwen2.5-coder:7b")


def design(case):
    api = f"POST {case['route']} takes a JSON object with {case['field']} ({case['type']}). Return HTTP 200 and a JSON object with {case['result']}."
    ui = f"Label the input {case['label']} and set its id and name to {case['field']}. Button text must be {case['button']}. Show the returned {case['result']} in an output element."
    rejection = f"Reject a {case['invalid']} with HTTP 400."
    return Design.model_validate(
        {
            "title": case["title"],
            "summary": case["brief"],
            "features": [api, ui],
            "entities": [case["field"], case["result"]],
            "endpoints": ["GET /", "POST " + case["route"]],
            "assumptions": [
                "Standalone FastAPI app with no external services or login."
            ],
            "acceptance": [case["brief"], rejection],
            "tasks": [
                {
                    "id": "service",
                    "role": "backend",
                    "description": f"Serve index.html on GET /. {api} {rejection}",
                    "files": ["app.py"],
                    "depends_on": [],
                },
                {
                    "id": "screen",
                    "role": "frontend",
                    "description": f"One HTML file with embedded JavaScript and CSS. Call the API using fetch. {ui}",
                    "files": ["index.html"],
                    "depends_on": [],
                },
            ],
        }
    )


def scenario(case, plan):
    def post(value):
        return {"method": "POST", "path": case["route"], "body": {case["field"]: value}}

    steps = [
        {
            **post(value),
            "status": 200,
            "expect": {case["result"]: result},
            "criterion": 1,
        }
        for value, result in case["examples"]
    ]
    steps.append({**post(case["invalid_input"]), "status": 400, "criterion": 2})
    actions = []
    for value, result in case["browser"]:
        actions.extend(
            [
                {"action": "fill", "target": case["field"], "text": value},
                {"action": "click", "target": case["button"]},
                {"action": "see", "text": result},
            ]
        )
    workflow = Workflow.model_validate({"steps": steps, "browser": actions})
    workflow.validate_plan(plan)
    return workflow


def fixture(case, target):
    """Known working implementations for the offline driver test only."""
    field = case["field"]
    numeric = case["type"] == "integer"
    if target == "app.py":
        invalid = "x<=0" if numeric else "not x.strip()"
        expression = (
            "(x+5)//6" if numeric else "''.join(word[0].upper() for word in x.split())"
        )
        if case["slug"] == "duration":
            expression = "f'{x//60}:{x%60:02d}'"
        elif case["slug"] == "shelf":
            invalid = "' ' in x"
            expression = "'-'.join(x[i:i+3].upper() for i in range(0,len(x),3))"
        return f"""from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse
app=FastAPI()
@app.get('/')
def home(): return FileResponse('index.html')
@app.post('{case["route"]}')
def process(body:dict):
    x=body['{field}']
    if {invalid}: raise HTTPException(400)
    return {{'{case["result"]}':{expression}}}
"""
    return f"""<label>{case["label"]}<input name="{field}"></label>
<button>{case["button"]}</button><output></output>
<script>
document.querySelector('button').onclick=async()=>{{
 const value=document.querySelector('input').value;
 const response=await fetch('{case["route"]}',{{method:'POST',headers:{{'Content-Type':'application/json'}},
 body:JSON.stringify({{{field}:{"+" if numeric else ""}value}})}});
 document.querySelector('output').textContent=(await response.json()).{case["result"]};
}};
</script>"""


def overlap(calls):
    return sum(
        max(0, min(a["end_ms"], b["end_ms"]) - max(a["start_ms"], b["start_ms"]))
        for i, a in enumerate(calls)
        for b in calls[i + 1 :]
        if a["target"] != b["target"]
    )


def measure(client, headers, idea, case, plan, workflow, mode, live, *, model, repairs):
    approval = {**APPROVAL, "model": model}
    calls = []
    original = Ollama.request
    start = time.monotonic()

    def elapsed():
        return round((time.monotonic() - start) * 1000)

    async def request(adapter, prompt, message, history, **kw):
        target = json.loads(message)["requested_file"]
        call = {
            "target": target,
            "start_ms": elapsed(),
            "prompt_tokens": None,
            "completion_tokens": None,
        }
        calls.append(call)
        try:
            if live:
                reply, usage = await original(adapter, prompt, message, history, **kw)
                for key in ("prompt_tokens", "completion_tokens"):
                    call[key] = (usage or {}).get(key)
                return reply, usage
            await asyncio.sleep(0.02)
            return json.dumps(
                {"tool": "create", "path": target, "content": fixture(case, target)}
            ), None
        finally:
            call["end_ms"] = elapsed()

    with patch.object(Ollama, "request", request):
        key = (
            client.post(
                f"/ideas/{idea}/drafts",
                headers=headers,
                json={**approval, "mode": mode},
            )
            .raise_for_status()
            .json()["id"]
        )
        draft = wait_for(client, key, 1230)
    path = f"/drafts/{key}"
    row = {
        "case": case["slug"],
        "mode": mode,
        "model": model if live else "fixture",
        "repair_limit": repairs,
        "repairs": [],
        "first_pass": False,
        "plan": fingerprint(plan.model_dump()),
        "scenario": fingerprint(workflow.model_dump()),
        "draft": draft["status"],
        "calls": calls,
        "call_limit": draft["limit"],
        "overlap_ms": overlap(calls),
        "build_ms": elapsed(),
        "verified": False,
        "failure": None,
        "archive_sha256": None,
    }
    if draft["status"] != "generated":
        row["failure"] = "generation"
        return row

    async def fixture_repair(adapter, prompt, message, history, **kw):
        target = json.loads(message)["target"]
        return json.dumps(
            {"tool": "create", "path": target, "content": fixture(case, target)}
        ), None

    with (
        patch.object(verification, "derive_workflow", return_value=workflow),
        nullcontext() if live else patch.object(Ollama, "request", fixture_repair),
    ):
        attempt = (
            client.post(
                path + "/verifications",
                headers=headers,
                json={**approval, "suite": "plan", "repairs": repairs},
            )
            .raise_for_status()
            .json()["id"]
        )
        report = wait(client, path, attempt)
    row["checks"] = report["checks"]
    row["repairs"] = [r["path"] for r in report["repairs"]]
    row["first_pass"] = bool(
        report["checks"] and report["checks"][0]["result"] == "passed"
    )
    if report["status"] != "verified":
        row["failure"] = (
            report["checks"][-1]["result"] if report["checks"] else "verification"
        )
    else:
        bundle = (
            client.get(path + "/verifications/" + attempt + "/source.zip")
            .raise_for_status()
            .content
        )
        digest = hashlib.sha256(bundle).hexdigest()
        if digest != report["sha256"]:
            raise RuntimeError("Downloaded archive integrity failure")
        expected = draft["source"]
        if row["repairs"]:
            release = client.get(path + "/release").raise_for_status().json()
            if (
                release["id"] != attempt
                or client.get(path).raise_for_status().json()["source"] != expected
            ):
                raise RuntimeError("Release mismatch or source draft changed")
            changed = {p for p in expected if release["source"][p] != expected[p]}
            if changed != set(row["repairs"]):
                raise RuntimeError("Unexpected repair scope")
            expected = release["source"]
        files = verification.unpack(bundle, expected)
        with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
            if json.loads(archive.read("manifest.json"))["scenario"] != row["scenario"]:
                raise RuntimeError("Unexpected scenario fingerprint")
        row["archive_sha256"] = digest
        code = asyncio.run(verification.evaluate(plan, files, workflow))
        row["verified"] = code == 0
        if code:
            row["failure"] = f"download_replay_{code}"
    row["verification_ms"] = elapsed() - row["build_ms"]
    return row


def conditions(index, compare_models):
    if compare_models:
        pairs = [("parallel", model, 1) for model in MODELS]
    else:
        pairs = [(mode, APPROVAL["model"], 0) for mode in ("single", "parallel")]
    return pairs if index % 2 == 0 else pairs[::-1]


def run(client, live, output, compare_models=False):
    cases = (MODEL_CASES if compare_models else CASES).read_bytes()
    results = {
        "live": live,
        "comparison": "models" if compare_models else "scheduling",
        "model": ("paired" if compare_models else APPROVAL["model"])
        if live
        else "fixture",
        "cases_sha256": hashlib.sha256(cases).hexdigest(),
        "runs": [],
    }

    async def probe(*args, **kwargs):
        return '{"ok":true}', None

    headers = None
    for index, case in enumerate(json.loads(cases)):
        plan = design(case)
        checks = scenario(case, plan)
        idea = app.state.store.add_idea(
            {"brief": case["brief"], "plan": plan.model_dump()}
        )
        for mode, model, repairs in conditions(index, compare_models):
            print(
                "Starting", case["slug"], mode, model if live else "fixture", flush=True
            )
            if compare_models or headers is None:
                if live:
                    headers = session(client, model=model)
                else:
                    with patch.object(Ollama, "request", probe):
                        headers = session(client, model=model)
            row = measure(
                client,
                headers,
                idea["id"],
                case,
                plan,
                checks,
                mode,
                live,
                model=model,
                repairs=repairs,
            )
            results["runs"].append(row)
            output.write_text(json.dumps(results, indent=2), encoding="utf-8")
            print(
                row["draft"],
                row["verified"],
                row["failure"],
                row["build_ms"],
                flush=True,
            )
    return all(row["verified"] for row in results["runs"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use local Ollama for source generation"
    )
    parser.add_argument(
        "--compare-models",
        action="store_true",
        help="Run the M18 model comparison with one allowed repair",
    )
    args = parser.parse_args()
    root = Path.cwd()
    folder = root / ".runs" / ("heldout-" + uuid4().hex)
    folder.mkdir(parents=True)
    output = folder / "results.json"
    print(output, flush=True)
    with tempfile.TemporaryDirectory(dir=folder) as work:
        os.chdir(work)
        try:
            with TestClient(app) as client:
                passed = run(client, args.live, output, args.compare_models)
        finally:
            os.chdir(root)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
