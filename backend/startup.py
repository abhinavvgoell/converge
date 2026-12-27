"""Operator-initiated offline startup checks. No generated commands or log forwarding."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime
from threading import Event
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StrictBool, ValidationError

from .adapters import RunError
from .drafts import draft
from .ideas import Design, SourcePath, StrictModel, get_idea
from .sandbox import CHECKS, bounded_job, run_container
from .source_tree import Tree, entrypoint
from .store import Conflict

router = APIRouter()
SCRIPT = CHECKS.with_name("check_draft.py")
DEADLINE = 20


class Consent(StrictModel):
    approved: StrictBool


class Report(BaseModel):
    outcome: Literal[
        "started",
        "dependency",
        "syntax",
        "startup",
        "homepage",
        "timeout",
        "unavailable",
    ]
    detail: str
    entry: SourcePath
    checked_at: datetime


# Report fixed diagnostics only, regardless of what the generated process prints.
RESULTS = {
    0: (
        "started",
        "FastAPI started and GET / returned HTTP 200 with HTML. Features remain unverified.",
    ),
    30: (
        "dependency",
        "An import is outside the approved set or a project module shadows a runtime package.",
    ),
    31: ("syntax", "A Python file could not be parsed."),
    32: (
        "startup",
        "The server exited before responding. Check imports, initialization and the FastAPI app object.",
    ),
    33: ("homepage", "GET / must return HTTP 200 and a nonempty text/html body."),
    34: ("timeout", "The server or homepage exceeded its time limit."),
    125: (
        "unavailable",
        "Check Docker Desktop and the local harness-check:local image.",
    ),
}


def prepare(plan: Design, source: dict[str, str]) -> tuple[str, bytes]:
    tree = Tree(plan)
    tree.load(source)
    files = tree.snapshot()
    entry = entrypoint(list(tree.owners))
    payload = json.dumps({"files": files, "entry": entry}, ensure_ascii=False).encode()
    return entry, payload


def check(
    entry: str, payload: bytes, *, stop: Event | None = None, timeout=DEADLINE
) -> Report:
    try:
        code, _ = run_container(payload, SCRIPT, timeout, stop)
    except subprocess.TimeoutExpired:
        code = 34
    except OSError:
        code = 125
    outcome, detail = RESULTS.get(code, RESULTS[125])
    return Report(
        outcome=outcome, detail=detail, entry=entry, checked_at=datetime.now(UTC)
    )


@router.get("/drafts/{key}/startup")
def latest(request: Request, key: str) -> Report | None:
    draft(request, key)
    return request.app.state.store.startup(key)


@router.post("/drafts/{key}/startup")
async def startup(request: Request, key: str, consent: Consent) -> Report:
    if not consent.approved:
        raise HTTPException(422, "Approve the startup check first")
    app = request.app.state
    current = draft(request, key)
    if current["status"] != "generated" or not isinstance(current["source"], dict):
        raise Conflict("A complete generated draft is required")
    if app.tasks:
        raise Conflict("Wait for the active build, draft or startup check to finish")
    idea = get_idea(request, current["idea_id"])
    try:
        entry, payload = prepare(Design.model_validate(idea["plan"]), current["source"])
    except (RunError, ValidationError, UnicodeError):
        raise Conflict("Draft source does not match the approved file scope") from None
    job = asyncio.create_task(bounded_job(check, entry, payload))
    app.tasks[key] = job
    try:
        report = await job
        app.store.save_startup(key, report.model_dump(mode="json"))
        return report
    finally:
        app.tasks.pop(key, None)
