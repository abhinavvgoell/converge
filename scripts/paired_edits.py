"""Run identical development edits from one verified ZIP, using Docker for all app code."""

import argparse
import asyncio
import json
import os
import tempfile
import time
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend import verification
from backend.adapters import Live
from backend.ideas import Design
from backend.main import app
from backend.tests.test_acceptance import CASE, PAGE, PYTHON, SPEC
from backend.tests.test_connections import session
from backend.tests.test_drafts import APPROVAL
from backend.tests.test_releases import TARGET
from backend.workflows import Workflow

HELPERS = "static/metrics.js"
SPECIFICATION = deepcopy(SPEC)
SPECIFICATION["tasks"][1]["files"].append(HELPERS)
PLAN = Design.model_validate(SPECIFICATION)
FILES = {
    "app.py": PYTHON
    + """
@app.get("/metrics.js")
def metrics(): return FileResponse("static/metrics.js")
""",
    TARGET: PAGE.replace("<form>", '<script src="/metrics.js"></script><form>'),
    HELPERS: """function readingCount(rows){
    return rows.length;
}
function latestReading(rows){
    return rows.length ? rows[rows.length - 1].value : 0;
}
""",
}
TASKS = [
    ("Reading count", "readingCount", 1, 2),
    ("Latest reading", "latestReading", 37, 95),
]
ARMS = [("full", "auto"), ("retrieval", "auto"), ("retrieval", "fixed")]


def independent(label, expected):
    scenario = Workflow.model_validate(
        {
            "steps": [
                {
                    "criterion": 1,
                    "method": "POST",
                    "path": "/observations",
                    "body": {"value": 84},
                    "status": 200,
                    "expect": {"value": 84},
                },
                {
                    "criterion": 3,
                    "method": "POST",
                    "path": "/observations",
                    "body": {"value": -3},
                    "status": 400,
                },
                {
                    "criterion": 2,
                    "method": "GET",
                    "path": "/observations",
                    "status": 200,
                    "expect": {"length": 1},
                },
            ],
            "browser": [
                {"action": "fill", "target": "value", "text": "95"},
                {"action": "click", "target": "Add"},
                {"action": "see", "text": f"{label}: {expected}"},
                {"action": "reload"},
                {"action": "see", "text": f"{label}: {expected}"},
            ],
        }
    )
    scenario.validate_plan(PLAN)
    return scenario


async def fixture(self, prompt, message, history, **kwargs):
    if not kwargs.get("source"):
        return '{"ok":true}', None
    data = json.loads(message)
    label, helper, *_ = next(task for task in TASKS if task[1] in data["request"])
    if helper not in data["interfaces"]:
        raise verification.RunError("The relevant metric helper was absent")
    content = (
        FILES[TARGET]
        .replace("<form>", "<p></p><form>")
        .replace(
            " document.querySelector('ul')",
            f" document.querySelector('p').textContent='{label}: '+{helper}(rows);\n document.querySelector('ul')",
        )
    )
    return json.dumps({"tool": "create", "path": TARGET, "content": content}), None


def wait(client, path, attempt):
    deadline = time.monotonic() + 930
    while time.monotonic() < deadline:
        row = next(
            r
            for r in client.get(path + "/verifications").raise_for_status().json()
            if r["id"] == attempt
        )
        if row["status"] != "running":
            return row
        time.sleep(0.25)
    raise TimeoutError("Verification did not terminate")


def run(client, output, live):
    headers = session(client, auto=True)
    store = app.state.store
    idea = store.add_idea(
        {"brief": "Save and list observations", "plan": PLAN.model_dump()}
    )
    key = store.create_draft(idea["id"], {"status": "generating"})
    store.save_draft(key, {"status": "generated"}, FILES)
    path = f"/drafts/{key}"
    # One protected scenario for both modes, including the live edit experiment.
    with patch.object(verification, "derive", return_value=CASE):
        base = (
            client.post(path + "/verifications", json=APPROVAL, headers=headers)
            .raise_for_status()
            .json()["id"]
        )
        baseline = wait(client, path, base)
    if baseline["status"] != "verified":
        raise RuntimeError(baseline["stage"])
    results = []
    for index, (label, helper, start, end) in enumerate(TASKS):
        instruction = f"Add a paragraph above the form displaying {label}: N where N comes from the existing {helper}(rows) in metrics.js. Update the paragraph in load(). Preserve form submission and the list."
        for mode, routing in ARMS if index == 0 else reversed(ARMS):
            config = {
                **APPROVAL,
                "parent": base,
                "target": TARGET,
                "instruction": instruction,
                "visible": f"{label}: {start}",
                "context_mode": mode,
                "retrieval_budget": 384,
                "max_cost_microusd": 0,
            }
            if routing == "auto":
                config.update(
                    provider="auto",
                    model="auto",
                    candidates=[
                        {"provider": APPROVAL["provider"], "model": APPROVAL["model"]}
                    ],
                )
            before = time.monotonic()
            attempt = (
                client.post(path + "/edits", json=config, headers=headers)
                .raise_for_status()
                .json()["id"]
            )
            row = wait(client, path, attempt)
            result = {
                "task": label,
                "mode": mode,
                "routing": routing,
                "live": live,
                "base_sha256": baseline["sha256"],
                "status": row["status"],
                "stage": row["stage"],
                "checks": row["checks"],
                "usage": row["usage"],
                "context": row["context"],
                "elapsed_ms": round((time.monotonic() - before) * 1000),
                "extra_check": None,
            }
            if row["status"] == "verified":
                release = client.get(path + "/release").raise_for_status().json()
                if release["id"] != attempt:
                    raise RuntimeError("Unexpected version")
                result["extra_check"] = asyncio.run(
                    verification.evaluate(
                        PLAN, release["source"], independent(label, end)
                    )
                )
                client.post(
                    path + "/release",
                    json={"current": attempt, "attempt": base, "approved": True},
                ).raise_for_status()
            results.append(result)
            output.write_text(json.dumps(results, indent=2), encoding="utf-8")
            usage = row["usage"][-1] if row["usage"] else {}
            print(
                label,
                mode,
                routing,
                row["status"],
                result["extra_check"],
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
                flush=True,
            )
    return all(r["extra_check"] == 0 for r in results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use local Ollama for the six edit requests"
    )
    args = parser.parse_args()
    root = Path.cwd()
    folder = root / ".runs" / ("paired-" + uuid4().hex)
    folder.mkdir(parents=True)
    output = folder / "results.json"
    print(output, flush=True)
    with tempfile.TemporaryDirectory(dir=folder) as work:
        os.chdir(work)
        try:
            with (
                nullcontext() if args.live else patch.object(Live, "request", fixture),
                TestClient(app) as client,
            ):
                success = run(client, output, args.live)
        finally:
            os.chdir(root)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
