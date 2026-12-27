"""Compare first-pass reference builds with standard, full-file and FTS5 prompts."""

import argparse
import json
import tempfile
import time
from contextlib import chdir
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.store import ACTIVE
from scripts.demo import PROJECTS, save

MODES = ("standard", "full", "retrieval")


def trial(api, project_id, template, provider, mode, output):
    options = {
        "mode": "parallel",
        "provider": provider,
        "context_mode": mode,
        "max_repairs": 0,
        "max_calls": 2,
        "retrieval_budget": 768,
    }
    run = (
        api.post(f"/projects/{project_id}/runs", json=options).raise_for_status().json()
    )
    url = "/runs/" + run["id"]
    deadline = time.monotonic() + 210
    while run["status"] in ACTIVE:
        if time.monotonic() > deadline:
            api.post(url + "/cancel").raise_for_status()
        time.sleep(0.2)
        run = api.get(url).raise_for_status().json()
    usage = api.get(url + "/usage").raise_for_status().json()
    events = api.get(url + "/events").raise_for_status().json()
    save(
        output / f"{template}-{mode}.json",
        {"run": run, "events": events, "usage": usage},
    )
    data = [event["data"] for event in events]
    context = [item for item in data if item.get("type") == "context"]
    reported = usage["reported"]
    row = {
        "template": template,
        "mode": mode,
        "run_id": run["id"],
        "model": next((item["model"] for item in data if "model" in item), None),
        "revision": next(
            (item["revision"] for item in data if "revision" in item), None
        ),
        "source_bytes": sum(item["source_bytes"] for item in context),
        "estimated_source_tokens": sum(
            item["estimated_source_tokens"] for item in context
        ),
        "replies": usage["responses"],
        "prompt_tokens": reported["prompt_tokens"]
        if reported["prompt_tokens_calls"] == 2
        else None,
        "completion_tokens": reported["completion_tokens"]
        if reported["completion_tokens_calls"] == 2
        else None,
        "status": run["status"],
        "error": run["latest"].get("error"),
    }
    print(json.dumps(row), flush=True)
    return row


def compare(api, provider, output):
    rows = []
    for index, (template, (title, goal)) in enumerate(PROJECTS.items()):
        spec = {"title": title, "goal": goal, "template": template}
        project = api.post("/projects", json=spec).raise_for_status().json()
        # Rotate order to avoid always warming up the model with the same mode.
        offset = index % len(MODES)
        for mode in MODES[offset:] + MODES[:offset]:
            rows.append(trial(api, project["id"], template, provider, mode, output))
            save(output / "results.json", rows)
    return rows


def summarize(rows):
    summary = {}
    for mode in MODES:
        group = [row for row in rows if row["mode"] == mode]
        counts = [row["prompt_tokens"] for row in group]
        summary[mode] = {
            "passed": sum(row["status"] == "succeeded" for row in group),
            "runs": len(group),
            "prompt_tokens": sum(counts) if counts and None not in counts else None,
            "estimated_source_tokens": sum(
                row["estimated_source_tokens"] for row in group
            ),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use configured provider (18 requests)"
    )
    args = parser.parse_args()
    root = Path.cwd() / ".runs"
    root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(dir=root, prefix="ablation-"))
    print("Ablation output", output, flush=True)
    with chdir(output), TestClient(app) as api:
        rows = compare(api, "live" if args.live else "fixture", output)
    summary = summarize(rows)
    save(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
