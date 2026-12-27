"""Temporary Git repository containing only the two generated sources."""

import os
import subprocess
from pathlib import Path
from threading import Event

from .planning import OWNERS


class IntegrationError(RuntimeError):
    pass


def git(folder: Path, *args: str) -> str:
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0"
    )
    result = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Harness",
            "-c",
            "user.email=worker@localhost",
            "-c",
            "core.autocrlf=false",
            "-c",
            "core.hooksPath=" + os.devnull,
            *args,
        ],
        cwd=folder,
        env=env,
        capture_output=True,
        timeout=15,
        check=False,
    )
    if result.returncode:
        raise IntegrationError(f"Git {args[0]} failed")
    return result.stdout.decode("utf-8").strip()


class Workspace:
    def __init__(self, root: Path, files: dict[str, str], revision: str):
        self.root = root
        self.main = root / "combined"
        self.revision = revision
        self.main.mkdir()
        git(self.main, "init", "-b", "main")
        for name in OWNERS.values():
            (self.main / name).write_text(files[name], encoding="utf-8", newline="")
        git(self.main, "add", "--", *OWNERS.values())
        git(self.main, "commit", "-m", "Starter")
        self.base = git(self.main, "rev-parse", "HEAD")
        for role in OWNERS:
            git(self.main, "worktree", "add", "-b", role, str(root / role), self.base)

    def commit(self, role: str, files: dict[str, str]) -> dict:
        path = OWNERS[role]
        folder = self.root / role
        (folder / path).write_text(files[path], encoding="utf-8", newline="")
        git(folder, "add", "--", path)
        git(folder, "commit", "-m", role)
        return {
            "role": role,
            "path": path,
            "base": self.base,
            "revision": self.revision,
            "commit": git(folder, "rev-parse", "HEAD"),
        }

    def integrate(
        self, patches: dict[str, dict], stop: Event | None = None
    ) -> dict[str, str]:
        for role, path in OWNERS.items():
            patch = patches[role]
            head = git(self.main, "rev-parse", role)
            if (
                patch["revision"] != self.revision
                or patch["base"] != self.base
                or patch["role"] != role
                or patch["path"] != path
                or patch["commit"] != head
                or git(self.main, "rev-parse", head + "^") != self.base
                or git(self.main, "diff", "--name-only", self.base, head) != path
            ):
                raise IntegrationError("Patch scope, base or contract mismatch")
        for role in OWNERS:
            if stop and stop.is_set():
                raise IntegrationError("Integration cancelled")
            git(self.main, "merge", "--no-ff", "--no-edit", patches[role]["commit"])
        return {
            path: (self.main / path).read_bytes().decode() for path in OWNERS.values()
        }
