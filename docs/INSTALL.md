# Install and run Converge

## V2 · Local model and provider setup

Install the Python environment and sandbox images as below. Start the API on loopback with one worker. If you already run local Ollama on port 11434, use that installation. Otherwise the following PowerShell commands create a dedicated container using the CPU. Add `--gpus all` only on a compatible system with a tested GPU runtime. See [Ollama Docker instructions](https://docs.ollama.com/docker).

```powershell
docker run -d --cpus 6 --name converge-ollama -v converge-ollama:/root/.ollama -p 127.0.0.1:11434:11434 -e OLLAMA_NO_CLOUD=1 -e OLLAMA_NUM_PARALLEL=1 ollama/ollama@sha256:668c3d617fb5909328accbb74eb435e2fde5573a6b8227636c6d90fa0abf52b5
docker exec converge-ollama ollama pull qwen2.5-coder:3b
docker exec converge-ollama ollama list
```

After the initial install, use `docker start converge-ollama` and `docker stop converge-ollama`. Open [Models](http://127.0.0.1:8000/workspace#models), select Ollama, confirm the installed model ID, then **Test and connect**. The local service must be trusted. No key is needed. The same tab can use this model for requests until the session expires.

For the [M18 comparison](M18.md), also run `docker exec converge-ollama ollama pull qwen2.5-coder:7b`. On the benchmark machine Ollama listed 4.7 GB for 7B and 1.9 GB for 3B. Runtime memory is separate from disk usage. In **Models**, select **Ollama (local)** and type `qwen2.5-coder:7b` in **Model ID** before connecting. To switch back, reconnect with `qwen2.5-coder:3b`. This replaces the Ollama selection for that tab. With [M19](M19.md), **Parallel workers** automatically take turns on a shared local port. Choose **One task at a time** to also pass completed files to the next task.

For a hosted model choose the matching provider, enter the exact model ID and API key and test it. This sends a short, potentially billable JSON request to that service. Models must accept the provider's chat or messages format and follow JSON instructions. Only enable automatic routing if the service may receive build data. A successful probe verifies a response. Suitability for the task still needs testing. Disconnect after use. Never put credentials in a brief.

After connecting a model, open **New project** in the same tab. Choose **Describe an idea** to save a custom design or **Build a starter** to run one of the original examples. After reviewing the plan, select a coding model and approve the revision to create a source draft. Existing installations receive the new SQLite table automatically at API startup. Restart the API after pulling code changes. Keep the working directory unchanged to retain local history.

For [draft startup checks](M12.md), build `harness-check:local` from this repository as shown below and keep Docker Desktop running. A model connection is optional when checking an existing draft. The check uses the local image with pulling disabled. Rebuild after changes to the image or its pinned requirements.

For [workflow checks and release](M13.md), also build `harness-browser:local` using the browser Dockerfile below. Restart the API after updates to the harness or its check scripts. Open a completed draft and choose a model and workflow. Automatic uses the form suite for a GET and POST pair on the same path. Choose Plan scenario for calculations or other multi-step behavior. Repairs are optional. Downloads and [interactive previews](M14.md) of verified attempts need no model connection. Close preview before starting an edit or build. Run the standard single-process Uvicorn command for subprocess support.

For [release edit retrieval](M15.md), use Python with SQLite FTS5. There is no separate index service. To allow routing, opt in while connecting the session model, then explicitly select eligible models under **Request a change**. Server profiles are configured as described in [routing setup](../README.md#route-calls-by-assignment). Hosted session rates are unknown and excluded under a reservation limit.

## Shared environment and sandbox setup

These instructions use PowerShell on Windows. Start in a new terminal with Git, Python 3.12 and Docker Desktop available. Use the Linux container engine. The repository is private. Use a Git identity that already has access. No model key is needed for the default demo.

## 1. Check the machine

```powershell
git --version
python --version
docker info --format '{{.OSType}}'
```

Expect Python 3.12.x and `linux`. If Windows opens the Store or selects a different interpreter, substitute the full path to a Python 3.12 executable in the virtual environment command. A working Python launcher can also run `py -3.12 -m venv .venv`.

## 2. Prepare a clean checkout

Skip the first two commands when already in a checkout. Keep the same working directory for the remaining steps.

```powershell
git clone https://github.com/abhinavvgoell/converge.git
Set-Location converge
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE test USING fts5(body)')"
.venv\Scripts\python.exe -m pytest -q
```

The last command runs the default suite in a fresh terminal with no test opt-ins. Tests requiring containers or a live model are skipped.

## 3. Build the two sandbox images

Run the commands in order. The browser image extends the first image. Initial installation needs network access for packages and container layers. Generated projects run with networking disabled.

```powershell
docker build -t harness-check:local sandbox
docker build -f sandbox/Dockerfile.browser -t harness-browser:local sandbox
$env:TEST_DOCKER = '1'
$env:TEST_BROWSER = '1'
.venv\Scripts\python.exe -m pytest -q
```

## 4. Run the demo

For the [V2 comparison](M16.md), use the offline implementation first. The second command needs the local Ollama setup above. It can take several minutes. Both run from a separate temporary database and write a local results file. They leave the workspace database untouched.

```powershell
.venv\Scripts\python.exe -m scripts.heldout
.venv\Scripts\python.exe -m scripts.heldout --live
```

For the earlier starter demos, use these commands.

```powershell
.venv\Scripts\python.exe -m scripts.demo
.venv\Scripts\python.exe -m scripts.demo --template expense --repair-demo
```

The first command builds three projects. The second deliberately breaks the first fixture summary and checks that only app.py is repaired. Each command prints a unique output directory. For each successful project, inspect the following files.

| File | What to check |
|---|---|
| `plan.json` | Shared revision, task dependencies and file ownership |
| `report.json` | Run status, dispatches, commit events, check results and any injected fault |
| `source.zip` | Generated files, requirements, setup instructions and manifest |
| `preview.png` | Chromium screenshot taken during replay of the exported app |

Successful replay means a fresh container rechecked the source files extracted from the ZIP using prepared dependencies. The runner does not test a new pip installation inside each generated project. Treat exports as untrusted code and keep them isolated.

## 5. Use the API

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [interactive API documentation](http://127.0.0.1:8000/docs) or use [the PowerShell example](../README.md#run-a-project) from a second shell. Stop the server with Ctrl+C. One server owns `.runs/state.sqlite`. Restart it from the same directory to inspect interrupted runs. The demo uses a separate in-process API and needs no running server.

For live calls, follow the [local model setup](../README.md#reproduce-the-local-model-smoke-test) before starting the server, or configure an authorized endpoint. Set variables in the process environment. The application does not load .env automatically. The [full test configuration](M6.md#reproduction) enables both wire formats on one local model.

## Troubleshooting

| Symptom | First check |
|---|---|
| No matching Python installation | Check the path used for the venv. Run `.venv\Scripts\python.exe --version`. |
| FTS5 unavailable | Use a Python 3.12 distribution with SQLite FTS5 enabled. Retrieval and its tests use it. |
| Exit 125 or browser setup exit 21 | Check `docker info`, then run both image builds again. The sandbox uses local image names and disables automatic pulls. |
| HTTP 422 at submission | Inspect request validation and `GET /models`. Confirm the model and endpoint environment variables in the server shell. |
| HTTP 409 | Check active runs and the requested transition. Downloads require success. Resume requires interrupted status. |
| Summary exit 19 | Inspect the repair events. This failure is expected once in the controlled repair demo. |
| Browser exit 20 | Inspect the failed check and owner in the event list. The generated interface must pass the Chromium workflow. |

Keep logs, prompts, generated source and credentials private. See [reuse terms](REUSE.md).
