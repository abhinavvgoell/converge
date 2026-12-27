# Converge

**[Open Converge](https://converge-harness.vercel.app/workspace)** · [Vercel deployment](deploy/README.md) · [Roadmap and exit gates](docs/ROADMAP.md) · [Backlog](docs/BACKLOG.md) · [Scope](docs/PRD.md)

Converge takes a web app brief from plan review through source generation, sandbox checks and a downloadable ZIP. One developer can assign models to tasks, run independent workers together and review the result in a local workspace. The supported stack is FastAPI, SQLite and plain HTML, CSS and JavaScript.

**Start with a custom project.** Connect a local Ollama model or a hosted provider, describe an idea and approve the plan. Review the generated files. A release requires independent workflow checks and clean ZIP replay. Open it in an isolated browser, request a single-file change or restore a prior version.

Generation is experimental. In the first comparison on two unseen briefs, local Qwen 3B produced four complete drafts. Independent checks blocked all four from release. After worker changes, two of four builds passed on those same briefs, one in each mode.

- [Local model comparison](docs/M18.md) covers 3B and 7B builds, a generation timeout and ZIP checks on two new briefs.
- [Targeted repairs](docs/M17.md) explain how to retry failed input validation and browser interactions.
- [V2 release and held-out results](docs/M16.md) cover single and parallel builds on two new briefs.
- [Retrieval measurements](docs/M15.md) compare full and retrieved source for the same edits.
- [Preview and version history](docs/M14.md) explain how to test and edit a release.
- [Earlier private backend release](docs/M7.md) covers the original template-based system.

[Watch the 43-second repair demo](docs/media/harness-demo.mp4) · [Install](docs/INSTALL.md) · [Architecture](docs/ARCHITECTURE.md) · [Measurements](docs/M6.md) · [Limitations](docs/LIMITATIONS.md) · [Portfolio notes](docs/PORTFOLIO.md)

## Original reference demos

The three reference apps use templates. Workers implement the summary and search expressions. Choose deterministic fixtures, a fixed model or profile-based routing. The API supports checkpoint recovery and opt-in SQLite FTS5 search. The command center runs on the same local server as the API.

| Todo | Expense Tracker | Inventory Tracker |
|---|---|---|
| [![Two open tasks](docs/media/todo.png)](docs/media/todo.png) | [![Two expenses totaling 12.55](docs/media/expense.png)](docs/media/expense.png) | [![One low-stock item](docs/media/inventory.png)](docs/media/inventory.png) |

These Chromium captures show exported apps during clean-container replay. The video follows an injected fixture failure. Separately, [all 27 local Qwen builds passed](docs/M6.md). The single worker had the shortest median time on these small tasks. See [benchmark commands](docs/EVALUATION.md#m6-implementation) and [retrieval results](docs/M5.md).

## Run locally

Use Python 3.12, Git on PATH and Docker Desktop with Linux containers. Run these PowerShell commands from the repository root. The default demo needs no model or API key.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
docker build -t harness-check:local sandbox
docker build -f sandbox/Dockerfile.browser -t harness-browser:local sandbox
$env:TEST_DOCKER = '1'
$env:TEST_BROWSER = '1'
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m scripts.demo
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open the [command center](http://127.0.0.1:8000/workspace). For custom generation, use **Models** and then **New project** and **Describe an idea**. For an offline walkthrough, select **New project**, choose a starter, save the plan and start a build. Select a stage to inspect its events. Use Checks to review verification, then inspect Source or download the ZIP. The local workspace requires no Node build. Keep the server on loopback as it has no user authentication.

Visit [API docs](http://127.0.0.1:8000/docs) to test GET /health and POST /fixtures/plan with `{"title":"Tasks","goal":"Track tasks"}`. For the default offline suite, run pytest in a fresh terminal without any TEST_* opt-ins.

The hosted beta gives each browser a separate workspace. Save your ZIP before leaving. See [deployment limits](deploy/README.md) and [source provenance](docs/REUSE.md).

## Plan your own app

Open [New project](http://127.0.0.1:8000/workspace#new) and choose **Describe an idea**. Give a concrete user flow and one edge case. For example, ask for a community seed library that tracks packets by variety and refuses a loan at zero stock. Choose a connected planner and generate the plan. Review its requirements, data, proposed routes, task dependencies and acceptance checks. Download the JSON or revise the brief. Saved revisions appear under **Idea plans** in the workspace.

## Generate a source draft

Review the exact plan revision, select a default coding model and optionally **Assign models by role**. Choose **Parallel workers** for independent assignments. Workers on the same local inference port [take turns](docs/M19.md) while keeping the same starting files. Separate endpoints can work concurrently. Choose **One task at a time** when each task should see the previous task's output. Select **Approve revision and generate**. Follow progress, cancel or reopen a draft under **Source drafts** on its plan.

After a restart, reconnect the same models and choose **Approve and resume** on an interrupted draft. Completed assignments are preserved and earlier calls count toward the limit. See [parallel generation and recovery](docs/M11.md). A completed draft lets you inspect unverified source as text. The three existing starters provide verified builds. See [source drafts](docs/M10.md), [planning details](docs/M9.md) and [connection options](docs/M8.md).

## Check a generated app

Open a completed draft and select **Check startup**. Converge runs the FastAPI entrypoint inside a disposable Docker container and requests the homepage. No model connection is needed for this step. The result is saved on the draft and **Check again** repeats the test with fresh temporary storage. A successful homepage response leaves the draft unverified. See [runtime setup, diagnostics and evidence](docs/M12.md).

## Verify a workflow and download a ZIP

On a completed custom draft, open **Verify and export**. Choose a connected model. Start with **Check only**, or allow up to two file repairs. A separate model request proposes test inputs from the requirements. Docker runs fixed API, persistence and Chromium checks. Converge replays the packaged source in a fresh container before enabling download. Repairs are included in the release and leave the original draft intact. See [supported workflows, commands and limitations](docs/M13.md).

## Preview and change a release

On a verified custom draft, choose **Open preview** to interact with the app in offline Chromium. Close preview to discard temporary data. Use **Release files** to inspect the tested source, then **Request a change** to edit one file with a connected model. Converge reruns the saved workflow and ZIP checks. **Version history** restores an earlier release without deleting later work. See [M14 instructions and evidence](docs/M14.md).

## Choose edit context and routing

Under **Request a change**, select **Search related files** to retrieve code from the selected release or **All related files** for the full comparison. The target file is always included. Choose an editing model or enable routing in **Models** and explicitly select the allowed candidates. A reservation limit of zero allows only known zero-rate requests. The verification report lists the source ranges, provider, token counts and cost estimates when available. See [M15 measurements and limits](docs/M15.md).

## V2 model connections

Open [Models](http://127.0.0.1:8000/workspace#models) in the same tab as your work. Test and connect a local Ollama model or a hosted OpenAI, Anthropic, DeepSeek or Gemini model. [Setup and privacy](docs/INSTALL.md) covers the local model and provider credentials. Keys expire after an hour of inactivity or an API restart. Server-configured providers remain available separately. A model test may incur charges.

## Reference builds

For a repeatable repair demonstration, run `.venv\Scripts\python.exe -m scripts.demo --template expense --repair-demo`. This deliberately changes the first fixture summary to −1. Watch check 19 reject it, then the backend worker correct app.py. The command fails if the expected repair is missing. It cannot be combined with `--live`.

The demo starts its own in-process API, builds all three projects in parallel-worker mode one project at a time and prints a fresh directory under `.runs`. Each project includes `plan.json`, `report.json`, `source.zip` and `preview.png`. The demo checks the downloaded ZIP's hashes and runs it again in a fresh container. Use `--template expense` for one project. Add `--live` after configuring a model below.

| POST /projects template | Summary | Search |
|---|---|---|
| `todo` | Number of unfinished tasks | Task title |
| `expense` | Sum of positive integer cents, displayed with two decimals | Category |
| `inventory` | Number of products at or below their individual threshold | Product name |

The template defines the schema, CRUD routes, validation and basic form. The two worker assignments produce the Python summary and JavaScript search expressions. The title labels the page. The goal is recorded with the specification. Custom behavior outside this table requires extending the template. Omitting the template keeps the original task starter. The single-worker mode needs two turns for reference builds.

Tests check API validation, database persistence across a restart, summary responses and browser interactions. The Chromium image runs in a disposable network-disabled container. Each successful API run exposes the ZIP and the following source inspection routes.

- `GET /runs/{id}/artifacts` lists files and byte sizes.
- `GET /runs/{id}/artifacts/files/index.html` returns the requested file as JSON text. Substitute another listed name to inspect it.
- `GET /runs/{id}/artifacts/source.zip` downloads the two app files, setup instructions, requirements and verification manifest.

## Run a project

With the server running, use another PowerShell session. Use one server process per database. The single-agent baseline admits one active run at a time.

```powershell
$api = 'http://127.0.0.1:8000'
$spec = @{title='Expense Tracker'; template='expense'; goal='Track expenses by category and total all amounts'}
$project = Invoke-RestMethod "$api/projects" -Method Post -ContentType application/json -Body ($spec | ConvertTo-Json)
Invoke-RestMethod "$api/projects/$($project.id)/plan" -Method Post
$options = @{provider='fixture'; mode='parallel'; max_turns=6}
$run = Invoke-RestMethod "$api/projects/$($project.id)/runs" -Method Post -ContentType application/json -Body ($options | ConvertTo-Json)
$url = "$api/runs/$($run.id)"
do {
    Start-Sleep -Milliseconds 500
    $run = Invoke-RestMethod $url
} while ($run.status -in 'queued','running','verifying')
Invoke-RestMethod "$url/events?after=0"
if ($run.status -eq 'succeeded') {
    Invoke-WebRequest "$url/artifacts/source.zip" -OutFile "$($run.id).zip"
}
```

Set `HARNESS_BASE_URL` (including /v1), `HARNESS_MODEL` and, for remote HTTPS endpoints, `HARNESS_API_KEY` in the server environment before launch. Use `provider='live'` in the request to send the spec and subsequent tool history to that model. The example environment file documents names only. Local loopback endpoints can run without a key. The adapter expects JSON object mode and accepts reported prompt and completion counts. The server enforces 1–12 turns and a 180-second deadline.

POST to `/runs/{id}/cancel` to stop active work. A restart marks unfinished runs interrupted. Successful downloads include setup instructions and SHA-256 hashes. Checks cover homepage delivery and CRUD behavior. Goal-specific changes require their own acceptance checks. Keep generated code isolated during review.

Set `TEST_LIVE=1` alongside `TEST_DOCKER=1` to run the optional model test. It requests a heading edit and checks the resulting ZIP. The offline suite uses fixtures. Run `.venv\Scripts\ruff.exe check backend sandbox templates` for lint.

### Second provider

Set `HARNESS_MESSAGES_MODEL`, `HARNESS_MESSAGES_BASE_URL` (including /v1) and, for remote HTTPS, `HARNESS_MESSAGES_API_KEY`. Choose `provider='messages'` for the [Anthropic Messages format](https://platform.claude.com/docs/en/api/messages/create). Use an instruction-following model that can return one JSON object in a single text block. `GET /models` lists configured adapters and capabilities without keys or endpoint addresses. It checks configuration locally. It does not probe network health.

The local server below supports both wire formats. For a loopback test, set `$env:HARNESS_MESSAGES_MODEL='qwen-coder'`, `$env:HARNESS_MESSAGES_BASE_URL='http://127.0.0.1:18876/v1'` and `$env:TEST_MESSAGES='1'` with no Messages key. Run `.venv\Scripts\python.exe -m pytest -q backend/tests/test_adapters.py` with Docker and the browser image ready.

### Route calls by assignment

Set server profiles before starting the API. The example strengths are illustrative operator preferences. Use `provider='auto'` to allow requests to any eligible configured endpoint. A remote endpoint can receive source and tool history. Leave its model variable unset or disable its profile if it should receive no traffic.

```powershell
$env:HARNESS_PROFILE='{"context_tokens":4096,"strengths":{"backend":90,"repair":90}}'
$env:HARNESS_MESSAGES_PROFILE='{"context_tokens":4096,"strengths":{"frontend":90}}'
$options = @{provider='auto'; mode='parallel'; max_calls=6}
```

Profiles accept `enabled`, `tools` (can return structured edits), `context_tokens`, `strengths` for backend, frontend, general and repair (0–100), `latency_ms`, `input_rate` and `output_rate`. Rates are integer microdollars per thousand tokens. Omit unknown measurements. The router filters configuration, capabilities, context and remaining budget, then prefers higher strength, lower reservation, lower latency and finally alphabetical provider name. Missing costs and latencies rank last within ties. No background probes or automatic retries to another service occur.

Optionally add `max_cost_microusd` to auto runs. Both rates must then be present. Before every dispatch the router reserves the estimated input allowance (UTF-8 bytes plus chat framing) and 2,048 output tokens, rounded up to a whole microdollar. Reservations stay spent across retries and restarts. The limit controls estimates only. Provider tokenization, pricing and actual charges may differ. Check dispatch events for chosen model and profile, or `/usage` for total reservations.

If no model qualifies at dispatch, the run pauses as `interrupted`. Review the error before resuming. A changed pool or profile invalidates saved work. A higher run budget requires a new run. If no adapter is configured at submission the API returns 422.

### Original task starter

Use the same project creation and polling flow with these inputs for the original task-count feature.

```powershell
$spec = @{title='Study'; goal='Show task count'}
$options = @{provider='fixture'; mode='parallel'; max_turns=6}
```

After creating the project, preview its contract with `Invoke-RestMethod "$api/projects/$($project.id)/plan" -Method Post`. Each worker receives the same snapshot and owns one file. Git must be on PATH. Workers commit to separate temporary worktrees. Integration checks ownership, base commit and contract revision before merging backend then frontend. The run events retain commit identifiers and task timings after workspace cleanup.

Docker checks CRUD, the summary count after insertion and deletion, and the page's reference to /summary. Browser rendering still needs separate validation. Two overlapping worker tasks may share a single inference queue. Elapsed overlap alone cannot establish a speed improvement.

### Resume after an interruption

Restart the server from the same directory and inspect the original run URL. When its status is `interrupted`, call `Invoke-RestMethod "$url/resume" -Method Post` and poll the same URL. Active, cancelled and finished runs cannot start another attempt through this endpoint. The server still allows one active run at a time.

Completed workers are restored into fresh Git worktrees. A saved integrated build goes straight to verification, including any completed repairs. An unfinished worker starts its task again. Its previously dispatched calls still count, as do repair attempts. Each resume has a new 180-second window. Changed plans, starter files or model names invalidate the saved sources. Check `/events` for `checkpoint`, `restored` and `invalidated` records. Keep the local SQLite database private and trusted.

### Give workers source context

Add `context_mode='retrieval'; retrieval_budget=768` to the PowerShell options table to include relevant code snippets in each worker request. This uses the FTS5 extension included in the tested Python 3.12 SQLite build. The budget accepts 64–4096 UTF-8 bytes per request, including location headers. It caps automatic excerpts only. Instructions, tool history, explicit file reads and replies are separate.

The default `standard` keeps the original prompts. The comparison mode `full` includes the complete eligible source up to 32 KiB and fails if it exceeds that limit. With a live provider, both opt-in modes send source to the configured endpoint. Events show ranges, bytes and estimated source tokens. Use the usage endpoint for provider-reported totals.

### Inspect and limit repairs

For a parallel run use `@{provider='fixture'; mode='parallel'; max_turns=6; max_calls=18; max_repairs=4}`. A shared call counter reserves a slot before each model or fixture request. The limit spans both workers, retries and repairs. One worker may attempt at most two repairs. Use zero repairs to measure first-pass performance.

On a failed application check, inspect `GET /runs/{id}/events` for the check, expected behavior, exit code, owner and attempt. The worker can edit only its assigned file in the integrated snapshot. The original Git worktrees are temporary. Repair events store the changed file hash. All acceptance checks run again before a ZIP becomes available. Fixture repair regenerates the affected component. Live repair uses model edits. Infrastructure failures terminate the run.

`GET /runs/{id}/usage` reports dispatched calls, replies, repair attempts, estimated tokens and provider counts. Estimates use roughly four characters per token for successful live exchanges. Missing provider figures and unknown dollar charges are null. The enforced budget counts calls. It does not cap provider charges.

### Reproduce the local model smoke test

The small Qwen model is suitable for narrow edits. The following PowerShell setup downloads about 491 MB of weights on first use. Keep Docker Desktop running and build the check image first.

```powershell
$modelDir = New-Item -ItemType Directory -Force -Path "$env:TEMP\harness-m1-model"
$weights = Join-Path $modelDir.FullName 'qwen.gguf'
if (!(Test-Path -LiteralPath $weights)) {
    curl.exe -fsSL 'https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-0.5b-instruct-q4_k_m.gguf' -o $weights
}
if ((Get-FileHash -LiteralPath $weights).Hash -ne '1d9614638d18024d0fbb36575a15f1302a3adf044df10345688ec4f6e1c4ff32') {
    throw 'Unexpected weights checksum'
}
$image = 'ghcr.io/ggml-org/llama.cpp@sha256:2819eb6e66a3748779389ee00ad9fa3b70671db6f066fa259931b732b5e72c10'
docker run --rm -d --name harness-m1-qwen -p 127.0.0.1:18876:8080 --cpus=4 --memory=2g --mount "type=bind,src=$modelDir,dst=/model,readonly" $image -m /model/qwen.gguf -a qwen-coder --host 0.0.0.0 --port 8080 -c 8192 -t 4 -np 2 --load-mode none
$env:HARNESS_BASE_URL = 'http://127.0.0.1:18876/v1'
$env:HARNESS_MODEL = 'qwen-coder'
Remove-Item Env:HARNESS_API_KEY -ErrorAction SilentlyContinue
$env:TEST_LIVE = '1'
$env:TEST_DOCKER = '1'
```

Once `Invoke-RestMethod http://127.0.0.1:18876/health` reports OK, run `.venv\Scripts\python.exe -m pytest -q -s` or launch Uvicorn from that shell. Stop the model after use with `docker stop harness-m1-qwen`.

For a live UI build, restart the API from the configured shell after any active run finishes. Open [Models](http://127.0.0.1:8000/workspace#models) to confirm the configuration, then choose Chat Completions on the project plan. To reproduce the two-adapter walkthrough, also set the loopback Messages variables and the two routing profiles above before launching the API. Choose Automatic routing and leave the cost limit blank when rates are unknown. Both adapters use the same local Qwen weights in this setup.

For the recovery suite add `$env:TEST_LIVE_REPAIR='1'`. This gives the model a fixed broken summary endpoint and verifies the repair in Docker. The separate offline integration test injects a bad count into a two-worker fixture build. Run `.venv\Scripts\python.exe -m scripts.demo --live` for three live reference builds.

## Start here

1. [Project charter](docs/PROJECT_CHARTER.md) — scope and success conditions.
2. [Product requirements](docs/PRD.md) — features, UX and acceptance criteria.
3. [Architecture](docs/ARCHITECTURE.md) — components, data, API and boundaries.
4. [Agent design](docs/AGENT_DESIGN.md) — prompts, contracts, scheduling and recovery.
5. [Roadmap](docs/ROADMAP.md) — phased implementation and exit gates.
6. [Backlog](docs/BACKLOG.md) — ordered development work.
7. [Evaluation](docs/EVALUATION.md) — experiments and resume evidence.
8. [Reuse plan](docs/REUSE.md) — Third-party source and attribution policy.
9. [Development instructions](AGENTS.md) — persistent implementation guidance.
10. [Decisions](docs/DECISIONS.md) — architectural choices and change control.

## Repository layout

```
harness/
  README.md
  AGENTS.md
  docs/
  backend/
    tests/
  frontend/
  sandbox/
  templates/
    fastapi-web/
    reference/
  scripts/
```

Keep generated projects, credentials and logs outside source control.
