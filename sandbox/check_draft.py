"""Trusted PID 1 in harness-check:local. Never import the project in this process."""

import ast
import http.client
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

APPROVED = sys.stdlib_module_names | {"fastapi", "starlette", "pydantic", "uvicorn"}
DEPENDENCY, SYNTAX, STARTUP, PAGE, TIMEOUT = 30, 31, 32, 33, 34
LAUNCH = """
import importlib, sys, uvicorn
from fastapi import FastAPI
from pathlib import Path
entry = Path(sys.argv[1])
sys.path[:0] = [str(Path.cwd()), str(entry.parent.resolve())]
module = importlib.import_module(".".join(entry.with_suffix("").parts))
if not isinstance(module.app, FastAPI):
    raise SystemExit(1)
uvicorn.run(module.app, host="127.0.0.1", port=8000, lifespan="on", access_log=False)
"""


def visible_pattern(text, flags=0):
    # The expected 42 must not match -42, 0.42 or 42.5.
    start = r"(?<![\w\u2212-])(?<!\d\.)" if text[:1].isdigit() else r"(?<!\w)"
    end = r"(?!\w|\.\d)" if text[-1:].isdigit() else r"(?!\w)"
    return re.compile(start + re.escape(text) + end, flags)


def check_visible(page, case):
    if case.get("visible"):
        page.get_by_text(visible_pattern(case["visible"])).first.wait_for(
            state="visible"
        )


def preflight(files, entry):
    modules = {Path(p).with_suffix("") for p in files if p.endswith(".py")}
    # Only import roots that can resolve from the project or entrypoint directory.
    local = {p.parts[0] for p in modules}
    local.update(p.stem for p in modules if p.parent == Path(entry).parent)
    if local & APPROVED:
        raise SystemExit(DEPENDENCY)
    for path, text in files.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(text.encode("utf-8"), filename=path)
        except (SyntaxError, ValueError, RecursionError):
            raise SystemExit(SYNTAX) from None
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                imports = [node.module]
            else:
                continue
            if any(name.split(".")[0] not in APPROVED | local for name in imports):
                raise SystemExit(DEPENDENCY)


def probe(server):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if server.poll() is not None:
            return STARTUP
        client = http.client.HTTPConnection("127.0.0.1", 8000, timeout=3)
        try:
            client.request("GET", "/")
            response = client.getresponse()
            mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
            if response.status == 200 and mime == "text/html" and response.read(1):
                return 0
            return PAGE
        except ConnectionRefusedError:
            time.sleep(0.1)
        except TimeoutError:
            return TIMEOUT
        except (OSError, http.client.HTTPException, ValueError):
            return PAGE
        finally:
            client.close()
    return TIMEOUT


def main():
    # Stop even if the host API disappears before it can remove the container.
    signal.signal(signal.SIGALRM, lambda *_: sys.exit(TIMEOUT))
    verify = sys.argv[1:] in (["verify"], ["plan"])
    interactive = sys.argv[1:] == ["preview"]
    signal.alarm(310 if interactive else 42 if verify else 17)
    payload = (
        json.loads(sys.stdin.buffer.readline()) if interactive else json.load(sys.stdin)
    )
    files, entry = payload["files"], payload["entry"]
    preflight(files, entry)
    root = Path("/tmp/project")
    root.mkdir()
    for name, text in files.items():
        path = root / name
        if not path.resolve().is_relative_to(root):
            raise SystemExit(STARTUP)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    if interactive:
        return launch(root, entry, "preview", None)
    result = launch(root, entry, "api" if verify else None, payload.get("scenario"))
    if result or not verify:
        return result
    return launch(root, entry, "browser", payload["scenario"])


def launch(root, entry, phase, case):
    with subprocess.Popen(
        [sys.executable, "-I", "-c", LAUNCH, entry],
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            result = probe(server)
            if result or not phase:
                return result
            if phase == "preview":
                return preview()  # noqa: F821 - trusted preview driver
            if sys.argv[1:] == ["plan"]:
                return plan_api(case) if phase == "api" else plan_browser(case)  # noqa: F821 - trusted plan_checks.py
            if phase == "api":
                return api_checks(case)  # noqa: F821 - trusted behavior.py supplied only in verification mode
            return browser_checks(case)  # noqa: F821
        finally:
            server.kill()


if __name__ == "__main__":
    raise SystemExit(main())
