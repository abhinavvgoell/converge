"""Run fixed container checks without mounting a host folder or sharing credentials."""

import asyncio
import json
import subprocess
import time
from functools import cache
from pathlib import Path
from threading import Event
from uuid import uuid4

CHECKS = Path(__file__).resolve().parents[1] / "sandbox" / "check.py"
REFERENCE_CHECKS = CHECKS.with_name("check_reference.py")
FILES = {"app.py", "index.html"}

CHECKS_BY_EXIT = {
    10: ("startup", "backend", "Start app:app on port 8000"),
    11: ("page", "backend", "GET / serves index.html"),
    12: ("validation", "backend", "Start empty and reject blank titles with 422"),
    13: ("create", "backend", "POST /items returns 201 and the new task"),
    14: ("update", "backend", "PUT /items/{id} updates title and done"),
    15: ("delete", "backend", "DELETE returns 204 then 404"),
    16: (
        "summary endpoint",
        "backend",
        "GET /summary returns total as an integer after create and delete",
    ),
    17: (
        "summary interface",
        "frontend",
        "Fetch /summary and display total in output#total",
    ),
    18: (
        "reference CRUD",
        "backend",
        "Validate input and preserve records across app restarts",
    ),
    19: (
        "reference summary",
        "backend",
        "Calculate the specified summary before and after updates",
    ),
    20: (
        "browser flow",
        "frontend",
        "Display filtered records, edit values and delete a record",
    ),
    21: (
        "browser setup",
        None,
        "Build harness-browser:local with Chromium and Playwright",
    ),
    125: (
        "Docker setup",
        None,
        "Check the Docker daemon and harness-check:local image",
    ),
}


class CheckFailed(RuntimeError):
    """Diagnostics selected by the host, never copied from untrusted output."""

    def __init__(self, code: int):
        self.code = code
        self.check, self.owner, self.expected = CHECKS_BY_EXIT.get(
            code, ("sandbox", None, "Inspect the local runner")
        )
        super().__init__(f"{self.check} check failed (exit {code})")

    def evidence(self):
        return {
            "check": self.check,
            "exit_code": self.code,
            "owner": self.owner,
            "expected": self.expected,
            "requirements": ["F07", "F08"],
        }


async def verify(files: dict[str, str], *, summary=False, template=None):
    await bounded_job(
        run_checks,
        files,
        summary=summary,
        template=template,
        timeout=45 if template else 20,
    )


async def bounded_job(function, *args, **kwargs):
    """Keep the admission slot until container cleanup finishes, including on shutdown."""
    stop = Event()
    job = asyncio.create_task(asyncio.to_thread(function, *args, stop=stop, **kwargs))
    try:
        return await asyncio.shield(job)
    except asyncio.CancelledError:
        stop.set()
        await asyncio.gather(job, return_exceptions=True)
        raise


def run_checks(
    files: dict[str, str],
    timeout: float = 20,
    *,
    stop: Event | None = None,
    summary=False,
    template=None,
    screenshot: Path | None = None,
) -> None:
    if files.keys() != FILES:
        raise ValueError("Only app.py and index.html are allowed")
    payload = json.dumps(files).encode()
    if len(payload) > 512 * 1024:
        raise ValueError("Starter exceeds 512 KiB")
    if template not in {None, "todo", "expense", "inventory"}:
        raise ValueError("Unknown check suite")
    if screenshot and not template:
        raise ValueError("Only reference builds support screenshots")
    result, image = run_container(
        payload,
        REFERENCE_CHECKS if template else CHECKS,
        timeout,
        stop,
        browser=bool(template),
        args=[template or ("summary" if summary else "crud")],
        capture=bool(screenshot),
    )
    if result:
        raise CheckFailed(result)
    if screenshot:
        if len(image) > 500000 or not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise CheckFailed(20)
        screenshot.write_bytes(image)


@cache
def trusted_script(script: Path, extension: Path | None) -> str:
    """Keep the same trusted driver for every retry and replay in this process."""
    prefix = extension.read_text(encoding="utf-8") + "\n" if extension else ""
    return prefix + script.read_text(encoding="utf-8")


def container_command(
    name: str, script: Path, browser: bool, extension: Path | None, args: tuple
) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=192" if browser else "--pids-limit=64",
        "--cpus=1",
        "--memory=768m" if browser else "--memory=256m",
        "--log-driver=none",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777",
        "harness-browser:local" if browser else "harness-check:local",
        trusted_script(script, extension),
        *args,
    ]


def run_container(
    payload: bytes,
    script: Path,
    timeout: float,
    stop: Event | None,
    *,
    browser=False,
    args=(),
    capture=False,
    extension: Path | None = None,
) -> tuple[int, bytes | None]:
    """Only trusted harness scripts are commands. Project files travel via stdin."""
    name = "harness-" + uuid4().hex
    command = container_command(name, script, browser, extension, args)
    if capture:
        command.append("capture")
    deadline = time.monotonic() + timeout
    with subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or (stop and stop.is_set()):
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    image, _ = process.communicate(
                        input=payload, timeout=min(remaining, 0.25)
                    )
                    break
                except subprocess.TimeoutExpired:
                    payload = None
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
                subprocess.run(
                    ["docker", "rm", "-f", name],
                    check=False,
                    timeout=10,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
    return process.returncode, image
