"""Package tracked runtime files for the sandbox base image."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    (ROOT / "dist").mkdir(exist_ok=True)
    subprocess.run(
        [
            "git",
            "archive",
            "--format=tar.gz",
            "--output=dist/base.tgz",
            "HEAD",
            "backend",
            "frontend",
            "sandbox",
            "templates",
            ":(exclude)backend/tests",
        ],
        cwd=ROOT,
        check=True,
    )
