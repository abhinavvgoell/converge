"""A single disposable Chromium session. No project ports or markup reach the host UI."""

import asyncio
import base64
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .ideas import StrictModel
from .releases import ReleaseID, read_release, require_current
from .sandbox import container_command
from .startup import SCRIPT, Consent, prepare
from .store import Conflict

router = APIRouter()
PATH = "/drafts/{key}/preview"
IDLE = 60
LIFETIME = 300
MAX_FRAME = 2_800_000


class Open(Consent):
    attempt: ReleaseID


class Click(StrictModel):
    action: Literal["click"]
    x: int = Field(ge=0, lt=1024)
    y: int = Field(ge=0, lt=640)


class TypeText(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    action: Literal["type"]
    text: str = Field(min_length=1, max_length=200)


class Press(StrictModel):
    action: Literal["key"]
    key: Literal[
        "Enter",
        "Tab",
        "Backspace",
        "Delete",
        "ArrowUp",
        "ArrowDown",
        "Escape",
        "Control+a",
    ]


class Scroll(StrictModel):
    action: Literal["scroll"]
    dy: int = Field(ge=-640, le=640)


class Control(StrictModel):
    action: Literal["frame", "reload", "stop"]


class Input(StrictModel):
    token: ReleaseID
    event: Annotated[
        Click | TypeText | Press | Scroll | Control, Field(discriminator="action")
    ]


async def read_frame(stream: asyncio.StreamReader) -> str:
    size = int.from_bytes(await stream.readexactly(4), "big")
    if not 33 <= size <= MAX_FRAME:
        raise ValueError()
    image = await stream.readexactly(size)
    if (
        not image.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        or image[16:24] != b"\x00\x00\x04\x00\x00\x00\x02\x80"
    ):
        raise ValueError()
    return base64.b64encode(image).decode("ascii")


async def cleanup(process, name):
    if process.stdin:
        process.stdin.close()
    try:
        await asyncio.wait_for(process.wait(), 2)
    except TimeoutError:
        if process.returncode is None:
            process.kill()
        # A partially read frame can fill the stdout pipe during shutdown.
        try:
            async with asyncio.timeout(3):
                while await process.stdout.read(65536):
                    pass
                await process.wait()
        except (TimeoutError, OSError):
            pass
    if process.returncode != 0:
        remove = await asyncio.create_subprocess_exec(
            "docker",
            "rm",
            "-f",
            name,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(remove.wait(), 8)
        except TimeoutError:
            remove.kill()
            await remove.wait()


class Preview:
    def __init__(self, key: str):
        self.key = key
        self.token = uuid4().hex
        self.commands = asyncio.Queue(maxsize=1)
        self.busy = False

    async def serve(self, payload: bytes):
        name = "harness-preview-" + uuid4().hex
        command = container_command(
            name, SCRIPT, True, SCRIPT.with_name("preview.py"), ("preview",)
        )
        process = None
        try:
            async with asyncio.timeout(LIFETIME):
                process = await asyncio.create_subprocess_exec(
                    *command,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                while True:
                    event, future = await asyncio.wait_for(self.commands.get(), IDLE)
                    if event and event.action == "stop":
                        return
                    async with asyncio.timeout(25 if event is None else 10):
                        line = (
                            payload
                            if event is None
                            else event.model_dump_json().encode()
                        )
                        process.stdin.write(line + b"\n")
                        await process.stdin.drain()
                        image = await read_frame(process.stdout)
                    if future.cancelled():
                        return
                    future.set_result(image)
        except (
            TimeoutError,
            OSError,
            ValueError,
            asyncio.IncompleteReadError,
            NotImplementedError,
        ):
            return
        finally:
            if process:
                await cleanup(process, name)

    async def send(self, event=None):
        if self.busy or self.job.done():
            raise Conflict("Preview is busy or closed")
        self.busy = True
        future = asyncio.get_running_loop().create_future()
        try:
            self.commands.put_nowait((event, future))
            await asyncio.wait((future, self.job), return_when=asyncio.FIRST_COMPLETED)
            if event and event.action == "stop":
                return {"closed": True}
            if not future.done():
                raise Conflict(
                    "Preview stopped or timed out. Check Docker and the browser image."
                )
            return {"token": self.token, "image": future.result()}
        finally:
            self.busy = False
            future.cancel()


@router.post(PATH)
async def start(request: Request, key: str, config: Open):
    app = request.app.state
    if not config.approved:
        raise HTTPException(422, "Approve preview first")
    if app.tasks:
        raise Conflict("Finish the active job or close preview first")
    require_current(app.store, key, config.attempt)
    plan, _, files, _ = read_release(request, key, config.attempt)
    _, payload = prepare(plan, files)
    session = Preview(key)
    app.preview = session
    session.job = asyncio.create_task(session.serve(payload))
    app.tasks["preview"] = session.job

    def clear(job):
        if app.preview is session:
            app.preview = None
            app.tasks.pop("preview", None)

    session.job.add_done_callback(clear)
    return await session.send()


@router.post(PATH + "/input")
async def send(request: Request, key: str, config: Input):
    session = request.app.state.preview
    if not session or session.key != key or session.token != config.token:
        raise Conflict("Preview expired. Open it again.")
    return await session.send(config.event)
