# Converge public deployment

The production site is https://converge-harness.vercel.app. Open /workspace from the landing page. Vercel builds pushes to `main` in [abhinavvgoell/converge](https://github.com/abhinavvgoell/converge) using `deploy/vercel` as the project root. A successful production build updates the live domain. This repository starts with the current source and deployment files.

## Isolation and lifetime

The hosted version uses a random 256-bit Secure HttpOnly browser cookie with a seven-day lifetime. Each browser profile shares one workspace across tabs. The gateway hashes the cookie to select a separate persistent Vercel Sandbox with a private loopback FastAPI server and SQLite file. No sandbox ports are published. Losing the cookie loses access. Cookie expiry does not delete the sandbox. Review retained workspaces and storage in Vercel. There is no account recovery, automatic retention cleanup, or per-person usage quota. The Hobby pool is shared and can be exhausted. This is a public beta.

The sandbox session has a 30-minute timeout. Resume can interrupt a build and requires reconnecting hosted providers. Export ZIPs promptly. Use individual hosted keys, never a shared owner key. Local Ollama is unavailable. No paid provider calls were made for verification.

## Deployment and evidence

Edit the hosted UI in `deploy/vercel/public` and the gateway in `deploy/vercel/api/cloud.mjs`. The Python backend and Docker images are stored separately in a Vercel Sandbox snapshot. For backend changes, package the committed files with `python deploy/package_backend.py`, rebuild and test the snapshot, and update its ID in the gateway before merging to `main`. A Git deployment alone does not refresh this snapshot.

The startup script configures cgroup v2 before starting Docker. It checks a memory-, CPU- and process-limited container before starting FastAPI. Preserve these checks. The local fixture verification command is .venv/Scripts/python.exe -m scripts.demo --template todo. The cloud test in deploy/verify_cloud.py creates two browser sessions and verifies project isolation, a fixture Todo build and ZIP retrieval. The browser test in deploy/smoke.cjs requires Chrome and playwright-core installed in deploy. Both consume sandbox quota. Production tests passed, including 404 for a different workspace's project, a 4009-byte ZIP, 401 without a workspace cookie and a connected Chrome command center. Hosted inference, long-term restore and load testing remain unverified.
