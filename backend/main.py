import asyncio
import io
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent import Offline, RunError, RunOptions, execute
from .connections import Sessions, choices, resolve
from .connections import router as connections
from .drafts import router as drafts
from .ideas import router as ideas
from .planning import plan_for
from .preview import router as preview
from .profiles import catalog
from .provider import FixtureProvider, Specification
from .releases import router as releases
from .routing import Router
from .startup import router as startup_checks
from .store import ACTIVE, Conflict, Store
from .verification import router as verifications


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = Store(Path(".runs/state.sqlite"))
    app.state.store.interrupt_pending()
    app.state.store.interrupt_drafts()
    app.state.store.interrupt_verifications()
    app.state.tasks = {}
    app.state.preview = None
    app.state.planning = asyncio.Lock()
    app.state.sessions = Sessions()
    cleaner = asyncio.create_task(app.state.sessions.cleanup())
    try:
        yield
    finally:
        cleaner.cancel()
        await asyncio.gather(cleaner, return_exceptions=True)
        app.state.sessions.items.clear()
        tasks = list(app.state.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        app.state.store.interrupt_pending()
        app.state.store.interrupt_drafts()
        app.state.store.interrupt_verifications()


app = FastAPI(title="Harness", lifespan=lifespan)
app.include_router(connections)
app.include_router(ideas)
app.include_router(drafts)
app.include_router(startup_checks)
app.include_router(verifications)
app.include_router(releases)
app.include_router(preview)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local_browser(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method not in {"GET", "HEAD"}
        and origin
        and origin != str(request.base_url).rstrip("/")
    ):
        return JSONResponse(
            {"detail": "Use the local workspace origin"}, status_code=403
        )
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith(("/connections", "/models")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/connections"):
        return JSONResponse(
            {"detail": "Check provider, model ID and key. Local models take no key."},
            status_code=422,
        )
    return await request_validation_exception_handler(request, exc)


ROOT = Path(__file__).resolve().parents[1]
app.mount("/ui", StaticFiles(directory=ROOT / "frontend"), name="ui")


@app.get("/", include_in_schema=False)
def landing():
    return FileResponse(ROOT / "frontend/index.html")


@app.get("/demo.mp4", include_in_schema=False)
def demo_video():
    return FileResponse(ROOT / "docs/media/harness-demo.mp4")


@app.get("/workspace", include_in_schema=False)
def workspace():
    return FileResponse(ROOT / "frontend/workspace.html")


class ProjectSummary(BaseModel):
    id: str
    spec: Specification


class RunSummary(ProjectSummary):
    status: str
    project_id: str
    created_at: str


@app.get("/projects")
def projects() -> list[ProjectSummary]:
    return app.state.store.projects()


@app.get("/runs")
def runs() -> list[RunSummary]:
    return app.state.store.runs()


@app.get("/health")
def health():
    return {"status": "ok", "provider": "fixture"}


@app.get("/models")
async def models(request: Request):
    return catalog() + [v.summary() for v in choices(request).values()]


@app.post("/fixtures/plan")
def preview(spec: Specification):
    return FixtureProvider().plan(spec)


@app.exception_handler(Conflict)
async def conflict(request: Request, exc: Conflict):
    return JSONResponse({"detail": str(exc)}, status_code=409)


def lookup(fetch, resource_id: str):
    try:
        return fetch(resource_id)
    except KeyError as error:
        raise HTTPException(404, "Resource missing") from error


@app.post("/projects", status_code=201)
def create_project(spec: Specification):
    return app.state.store.add_project(spec.model_dump())


@app.get("/projects/{project_id}")
def project(project_id: str):
    return lookup(app.state.store.project, project_id)


@app.get("/runs/{run_id}")
def run(run_id: str):
    return lookup(app.state.store.run, run_id)


@app.post("/projects/{project_id}/plan")
def plan(project_id: str):
    spec = Specification.model_validate(project(project_id)["spec"])
    preview = plan_for(spec)
    return {"revision": preview.contract.revision, "plan": preview}


@app.get("/runs/{run_id}/events")
def events(run_id: str, after: int = Query(default=0, ge=0)):
    run(run_id)
    return app.state.store.events(run_id, after)


@app.get("/runs/{run_id}/usage")
def usage(run_id: str):
    current = run(run_id)
    records = [event["data"] for event in app.state.store.events(run_id)]
    calls = [data for data in records if data.get("type") == "model"]
    estimates = [
        data["estimated_tokens"]
        for data in calls
        if data.get("estimated_tokens") is not None
    ]
    reported = {}
    reservations = [
        row.get("reserved_microusd") for row in records if row.get("type") == "dispatch"
    ]
    for field in ("prompt_tokens", "completion_tokens"):
        values = [
            data["usage"][field] for data in calls if field in (data.get("usage") or {})
        ]
        reported[field] = sum(values) if values else None
        reported[field + "_calls"] = len(values)
    return {
        "max_calls": current["config"].get("max_calls"),
        "dispatched": sum(data.get("type") == "dispatch" for data in records),
        "responses": len(calls),
        "repairs": sum(data.get("type") == "repair" for data in records),
        "estimated_tokens": sum(estimates) if estimates else None,
        "reported": reported,
        "billed_usd": None,
        "reserved_microusd": sum(reservations)
        if reservations and None not in reservations
        else None,
    }


@app.post("/projects/{project_id}/runs", status_code=202)
async def start(project_id: str, options: RunOptions, request: Request):
    spec = project(project_id)["spec"]
    provider = available_provider(options, request)
    run_id = app.state.store.create(spec, project_id, options.model_dump())
    return launch(run_id, provider)


@app.post("/runs/{run_id}/resume", status_code=202)
async def resume(run_id: str, request: Request):
    current = run(run_id)
    if current["status"] != "interrupted" or not current["project_id"]:
        raise Conflict("Only interrupted project runs can resume")
    provider = available_provider(RunOptions.model_validate(current["config"]), request)
    app.state.store.transition(run_id, "interrupted", "queued", {"type": "resume"})
    return launch(run_id, provider)


def available_provider(options: RunOptions, request: Request):
    if app.state.tasks:
        raise Conflict("Wait for the active run to finish")
    try:
        if options.provider == "auto":
            return Router(
                {
                    name: (item.adapter, item.profile())
                    for name, item in choices(request).items()
                    if item.auto
                }
            )
        return (
            Offline()
            if options.provider == "fixture"
            else resolve(request, options.provider)
        )
    except RunError as exc:
        raise HTTPException(422, str(exc)) from exc


def launch(run_id, provider):
    task = asyncio.create_task(execute(app.state.store, run_id, provider))
    app.state.tasks[run_id] = task
    task.add_done_callback(lambda _: app.state.tasks.pop(run_id, None))
    return run(run_id)


def verified_bundle(run_id: str) -> bytes:
    if run(run_id)["status"] != "succeeded":
        raise Conflict("No verified source available")
    return lookup(app.state.store.bundle, run_id)


@app.get("/runs/{run_id}/artifacts")
def artifacts(run_id: str):
    """List the files in a completed run, including previous releases."""
    with zipfile.ZipFile(io.BytesIO(verified_bundle(run_id))) as archive:
        return [
            {"name": item.filename, "bytes": item.file_size}
            for item in archive.infolist()
        ]


@app.get("/runs/{run_id}/artifacts/files/{name}")
def preview_file(run_id: str, name: str):
    """Return JSON text so viewing generated HTML cannot execute it on the API origin."""
    with zipfile.ZipFile(io.BytesIO(verified_bundle(run_id))) as archive:
        return {"name": name, "content": lookup(archive.read, name).decode("utf-8")}


@app.get("/runs/{run_id}/artifacts/source.zip")
def download(run_id: str):
    return Response(
        verified_bundle(run_id),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.zip"'},
    )


@app.post("/runs/{run_id}/cancel")
async def cancel(run_id: str):
    current = run(run_id)
    if current["status"] not in (*ACTIVE, "cancelled"):
        raise Conflict("Run has already finished")
    task = app.state.tasks.get(run_id)
    if current["status"] != "cancelled":
        app.state.store.transition(run_id, current["status"], "cancelled", {})
        if task:
            task.cancel()
    if task:
        await asyncio.shield(asyncio.gather(task, return_exceptions=True))
    return run(run_id)
