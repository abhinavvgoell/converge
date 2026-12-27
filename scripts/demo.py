"""Build reference projects through FastAPI and recheck their ZIPs in Docker."""

import argparse
import hashlib
import io
import json
import tempfile
import time
import zipfile
from contextlib import chdir, contextmanager, nullcontext
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.reference import Blueprint
from backend.sandbox import FILES, run_checks
from backend.store import ACTIVE

PROJECTS = {
    "todo": ("Todo", "Search tasks by title and count unfinished tasks."),
    "expense": (
        "Expense Tracker",
        "Filter expenses by category and sum all amounts in cents.",
    ),
    "inventory": (
        "Inventory Tracker",
        "Search products by name and count items at or below their threshold.",
    ),
}


def save(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


@contextmanager
def wrong_summary_once():
    """Inject the same fault as the benchmark test in this CLI process only."""
    original = Blueprint.example
    injected = False

    def example(blueprint, role):
        nonlocal injected
        if role == "backend" and not injected:
            injected = True
            return "-1"
        return original(blueprint, role)

    with patch.object(Blueprint, "example", example):
        yield


def trace(events, repair_demo):
    failures = []
    changes = []
    for event in events:
        data = event["data"]
        kind = data.get("type")
        if kind == "commit":
            print(f"  {data['task']} committed {data['path']} at {data['commit'][:8]}")
        elif kind == "merged":
            print(f"  Merged both workers at {data['commit'][:8]}")
        elif kind == "check_failed":
            failures.append(data["exit_code"])
            print(f"  Check {data['exit_code']} failed. {data['expected']}")
        elif kind == "repair_applied":
            changes.append(data["path"])
            print(f"  {data['owner']} repaired {data['path']}")
        elif kind == "verified":
            print(f"  Verification passed after {data['repairs']} repair(s)")
    if repair_demo and (failures != [19] or changes != ["app.py"]):
        raise RuntimeError("Expected one summary failure and one backend repair")


def build(api, template, provider, directory, *, repair_demo=False):
    if repair_demo and provider != "fixture":
        raise ValueError("The repair demonstration requires fixtures")
    title, goal = PROJECTS[template]
    project = (
        api.post("/projects", json={"title": title, "goal": goal, "template": template})
        .raise_for_status()
        .json()
    )
    path = "/projects/" + project["id"]
    preview = api.post(path + "/plan").raise_for_status().json()
    save(directory / "plan.json", preview)
    print(f"{title} | {provider} | contract {preview['revision'][:12]}", flush=True)
    if repair_demo:
        print("  Injecting a first-pass summary of -1", flush=True)
    run = (
        api.post(path + "/runs", json={"provider": provider, "mode": "parallel"})
        .raise_for_status()
        .json()
    )
    url = "/runs/" + run["id"]
    deadline = time.monotonic() + 210
    while run["status"] in ACTIVE:
        if time.monotonic() > deadline:
            api.post(url + "/cancel")
            raise TimeoutError("Run deadline reached")
        time.sleep(0.2)
        run = api.get(url).raise_for_status().json()
    usage = api.get(url + "/usage").raise_for_status().json()
    events = api.get(url + "/events").raise_for_status().json()
    save(
        directory / "report.json",
        {
            "run": run,
            "usage": usage,
            "events": events,
            "injected_summary": -1 if repair_demo else None,
        },
    )
    if run["status"] != "succeeded":
        raise RuntimeError(run["latest"])
    trace(events, repair_demo)
    bundle = api.get(url + "/artifacts/source.zip").raise_for_status().content
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if (
            manifest != run["latest"]
            or manifest["contract_revision"] != preview["revision"]
        ):
            raise ValueError("Manifest differs from approved contract")
        expected = FILES | {"README.md", "requirements.txt"}
        if set(manifest["sha256"]) != expected or sorted(archive.namelist()) != sorted(
            expected | {"manifest.json"}
        ):
            raise ValueError("Unexpected source archive contents")
        for name, digest in manifest["sha256"].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError("Export checksum mismatch")
        sources = {name: archive.read(name).decode() for name in FILES}
    run_checks(
        sources, template=template, timeout=45, screenshot=directory / "preview.png"
    )
    (directory / "source.zip").write_bytes(bundle)
    print(
        f"  {usage['responses']} replies. ZIP hashes and clean-container replay passed.",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    provider = parser.add_mutually_exclusive_group()
    provider.add_argument(
        "--live", action="store_true", help="Use the configured model for each worker"
    )
    provider.add_argument(
        "--repair-demo",
        action="store_true",
        help="Inject one incorrect fixture summary per project",
    )
    parser.add_argument(
        "--template", choices=PROJECTS, help="Limit the demo to one project"
    )
    args = parser.parse_args()
    root = Path.cwd() / ".runs"
    root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(dir=root, prefix="demo-"))
    print("Demo output", output, flush=True)
    # Start the in-process API with a fresh database to avoid interrupting other runs.
    with chdir(output), TestClient(app) as api:
        for template in [args.template] if args.template else PROJECTS:
            directory = output / template
            directory.mkdir()
            with wrong_summary_once() if args.repair_demo else nullcontext():
                build(
                    api,
                    template,
                    "live" if args.live else "fixture",
                    directory,
                    repair_demo=args.repair_demo,
                )


if __name__ == "__main__":
    main()
