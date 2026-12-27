"""Randomized, repeated end-to-end comparisons of the three reference build modes."""

import argparse
import hashlib
import itertools
import json
import random
import statistics
import tempfile
import time
from contextlib import chdir
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.planning import plan_for
from backend.provider import Specification
from backend.reference import reference_starter
from backend.store import ACTIVE
from scripts.demo import PROJECTS, save

MODES = {
    "single": {"mode": "single", "max_repairs": 0},
    "parallel": {"mode": "parallel", "max_repairs": 0},
    "parallel_repair": {"mode": "parallel", "max_repairs": 4},
}


def schedule(repeats, seed):
    order = list(itertools.product(PROJECTS, MODES, range(1, repeats + 1)))
    random.Random(seed).shuffle(order)
    return order


def overlap(events):
    times = {(e.get("task"), e.get("type")): e.get("elapsed_ms") for e in events}
    try:
        start = max(times[role, "started"] for role in ("backend", "frontend"))
        stop = min(times[role, "finished"] for role in ("backend", "frontend"))
    except KeyError:
        return None
    return max(stop - start, 0)


def trial(api, template, mode, repeat, provider):
    title, goal = PROJECTS[template]
    spec = Specification(title=title, goal=goal, template=template)
    starter = json.dumps(reference_starter(spec), sort_keys=True).encode()
    project = api.post("/projects", json=spec.model_dump()).raise_for_status().json()
    options = {
        "provider": provider,
        "max_calls": 6,
        "context_mode": "standard",
        **MODES[mode],
    }
    timestamp = datetime.now(UTC).isoformat()
    start = time.perf_counter()
    run = (
        api.post(f"/projects/{project['id']}/runs", json=options)
        .raise_for_status()
        .json()
    )
    url = "/runs/" + run["id"]
    while run["status"] in ACTIVE:
        if time.perf_counter() - start > 210:
            api.post(url + "/cancel").raise_for_status()
        time.sleep(0.05)
        run = api.get(url).raise_for_status().json()
    duration = round((time.perf_counter() - start) * 1000)
    usage = api.get(url + "/usage").raise_for_status().json()
    events = [
        event["data"] for event in api.get(url + "/events").raise_for_status().json()
    ]
    reported = usage["reported"]

    def tokens(field):
        if reported[field + "_calls"] == usage["dispatched"]:
            return reported[field]
        return None

    artifact = None
    if run["status"] == "succeeded":
        bundle = api.get(url + "/artifacts/source.zip").raise_for_status().content
        artifact = hashlib.sha256(bundle).hexdigest()
    failures = [e["exit_code"] for e in events if e.get("type") == "check_failed"]
    return {
        "run_id": run["id"],
        "fixture_id": template,
        "trial": repeat,
        "mode": mode,
        "provider": provider,
        "model_ids": sorted({e["model"] for e in events if "model" in e}),
        "starter_sha": hashlib.sha256(starter).hexdigest(),
        "contract_revision": plan_for(spec).contract.revision,
        "seed_if_supported": None,
        "timestamp": timestamp,
        "duration_ms": duration,
        "status": run["status"],
        "assertions_total": None,
        "assertions_passed": None,
        "input_tokens": tokens("prompt_tokens"),
        "output_tokens": tokens("completion_tokens"),
        "estimated_usd": None,
        "estimate_rate_date": None,
        "merge_conflicts": None
        if run["latest"].get("error") == "IntegrationError"
        else 0,
        "retries": 0,
        "repairs": usage["repairs"],
        "worker_overlap_ms": overlap(events),
        "error_kind": run["latest"].get("error"),
        "artifact_sha": artifact,
        "check_failures": failures,
        "calls": usage["dispatched"],
    }


def distribution(values):
    if not values:
        return None
    q1, mid, q3 = (
        statistics.quantiles(values, n=4, method="inclusive")
        if len(values) > 1
        else values * 3
    )
    return {"median": mid, "q1": q1, "q3": q3, "iqr": q3 - q1}


def summarize(rows):
    result = {}
    for mode in MODES:
        group = [row for row in rows if row["mode"] == mode]
        result[mode] = {
            "runs": len(group),
            "passed": sum(row["status"] == "succeeded" for row in group),
            "repairs": sum(row["repairs"] for row in group),
            "duration_ms": distribution([row["duration_ms"] for row in group]),
            "worker_overlap_ms": distribution(
                [
                    row["worker_overlap_ms"]
                    for row in group
                    if row["worker_overlap_ms"] is not None
                ]
            ),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider", choices=["fixture", "live", "messages"], default="fixture"
    )
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--seed", type=int, default=610)
    args = parser.parse_args()
    root = Path.cwd() / ".runs"
    root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(dir=root, prefix="benchmark-"))
    print("Benchmark output", output, flush=True)
    rows = []
    save(output / "settings.json", {"modes": MODES, **vars(args)})
    with (
        chdir(output),
        TestClient(app) as api,
        (output / "trials.jsonl").open("w", encoding="utf-8") as stream,
    ):
        for template, mode, repeat in schedule(args.repeats, args.seed):
            row = trial(api, template, mode, repeat, args.provider)
            print(json.dumps(row), file=stream, flush=True)
            rows.append(row)
            print(
                len(rows), template, mode, row["status"], row["duration_ms"], flush=True
            )
    summary = summarize(rows)
    save(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
