# Harness backend architecture

## V2 boundaries

The browser talks to the local FastAPI process. Session connections map an opaque handle to adapters in memory. Keys stay outside SQLite, model prompts, workers and downloads. The operator can still configure server adapters. A planning request selects one model, validates a typed design and writes an immutable idea snapshot to SQLite. A parent link ties revisions together. Plans never enter the V1 starter run queue. Approval starts a draft for a saved revision. Runtime execution has a separate sandbox gate.

### Connection contract

`POST /connections` accepts provider, model, an optional key and an optional auto flag. Hosted connections use a fixed HTTPS origin and the provider's authentication header. Ollama uses local port 11434 without credentials. A bounded JSON probe must pass. The result includes an opaque session handle. Subsequent requests send that handle in `X-Converge-Session`. The tab keeps the handle in sessionStorage. Never log or share it. The server expires the handle after one idle hour. `GET /models` includes only the caller's session selections and the server catalog. `POST /connections/{provider}/remove` disconnects a selection. Only explicitly opted-in session connections join automatic routing. Keys are never part of RunOptions.

### Planning contract

`POST /ideas` takes a 10–4,000 character brief, a named provider and an optional parent ID. A single in-process lock admits one plan request at a time. A 270-second deadline covers up to two model calls. Ollama gets a JSON schema. Every transport goes through strict Pydantic validation. An invalid first design triggers a new content-only request. For this second attempt the server assigns the file layout and validates the complete graph again. Failed calls never create a row.

SQLite stores the brief, model ID, provider, call count, layout, stack and validated plan in a new `ideas` table. `GET /ideas` lists summaries in creation order, newest first. `GET /ideas/{id}` returns a complete snapshot. Parent links allow multiple revisions from the same brief. The service never reads a plan as a command or a V1 project. Plan validation cannot establish that the design satisfies the brief.

### Source drafts

[The draft API](../backend/drafts.py) requires approval for an immutable idea and exact model. The [scheduler](../backend/orchestration.py) revalidates the graph, resolves each role to an approved model and groups ready assignments in batches of one or two. The [coordinator](../backend/drafts.py) captures each wave's base once. If two pending workers share a loopback port, it dispatches them in plan order. A waiting worker starts no HTTP timeout and reserves no provider call. Independent endpoints can still run together. See [M19](M19.md). Each worker submits one file at a time. [The source tree](../backend/source_tree.py) implements list, read, literal search, create and unique replacement. The model sees only the approved brief, plan context, task, bounded prior excerpts and tool feedback. All operations target an in-memory collection of regular text files. Host path interpretation is unavailable.

One draft or starter can be active at a time. The coordinator validates each assignment against the shared contract, batch base, disjoint ownership and aggregate size limits. A SQLite transaction records progress and a private snapshot in draft_snapshots. Only the complete source and generated status are released together. Success, failure and cancellation delete the snapshot.

Restart changes generating to interrupted. [M11 resume](M11.md) requires fresh approval of the same configuration, the original plan and a valid snapshot. The server atomically changes interrupted back to generating. Legacy interrupted drafts require a new generation. Source uses JSON transport and textContent rendering. Drafts stay outside the verified artifact API. See [M10](M10.md).

### Draft startup

[The startup endpoint](../backend/startup.py) requires an explicit POST against a completed draft. It shares admission with draft generation and starter builds. The server revalidates the saved design and complete source tree, then sends only the entrypoint name and approved files over standard input to a fixed local Docker image.

[The in-container supervisor](../sandbox/check_draft.py) scans Python imports before materializing the project in temporary storage. It launches a separate process, probes GET / over loopback and terminates the server. The host maps a fixed exit code to a bounded report. SQLite stores the latest report per draft in draft_startup. The source, draft status and verified artifacts stay unchanged. See [M12](M12.md) for limits.

### Draft verification and release

[Verification](../backend/verification.py) starts from a complete draft and uses the shared job slot. Each attempt has a separate row in verifications. It starts running and ends verified, failed or interrupted. Restart interrupts unfinished attempts. The next attempt starts with the original draft. Every attempt selects one model for data design and any allowed repairs.

The [record form schema](../backend/acceptance.py) validates sample data for a fixed create/list workflow. The [plan schema](../backend/workflows.py) validates a sequence of HTTP examples and browser actions against declared routes and numbered acceptance criteria. The [plan interpreter](../sandbox/plan_checks.py) resolves references to earlier results inside the container, checks exact status and JSON values and repeats a final successful read after restart. The model proposes expectations, so check quality depends on the plan and model.

[M17](M17.md) maps a failing plan API step to the approved route template and requirement number. A browser action selects a fixed diagnostic and a likely source file. No sample values, raw HTTP responses or browser logs are added to the repair prompt. Each approved retry replaces one file. The existing report displays the same diagnostic the worker receives.

Both suites freeze their inputs for all repairs and release replay. The startup supervisor loads either the [record driver](../sandbox/behavior.py) or the plan interpreter inside the offline Chromium image. It checks the API, restarts the server on the same storage and exercises the browser. Fixed result codes guide repairs. Workers receive the plan, relevant source and a diagnostic. The harness keeps the frozen scenario separate from repair prompts.

A passing candidate becomes an in-memory ZIP with source hashes and setup files. The host checks names and contents and submits the unpacked files to another isolated run using the original scenario. A transaction writes the verified report and release together. A download must match both IDs and its saved SHA-256. See [M13](M13.md).

### Preview and release changes

The [release API](../backend/releases.py) checks the selected archive hash, plan and source digests before reading text into a validated tree. The latest successful verification or explicit restoration selects a release in release_heads. Each new verified ZIP and private scenario in release_cases commit together. A child attempt records the parent and edit request. Its owner can replace only the selected file. The harness checks the parent scenario digest and repeats the workflow on both the candidate and the archive. Selection is independent of draft status.

The [preview controller](../backend/preview.py) holds the job slot and a short-lived token in memory. A fixed [driver](../sandbox/preview.py) runs Chromium inside the offline application container. Input travels as validated data over stdin. Output consists of bounded PNG frames. No project port is published. See [M14](M14.md).

### Release edit retrieval and routing

[Edit dispatch](../backend/editing.py) keeps the selected release and complete target fixed. An in-memory SQLite FTS5 index covers only approved siblings from that release. The query uses the current instruction followed by up to three prior requests on this branch. A fresh index per edit prevents stale results after rollback. Record paths, lines, source size and parent ID in the attempt report. The original two-file starter allowlist stays in place.

The operator can pin one model or specify an exact list of automatic candidates. Session candidates require explicit routing opt-in. Resolve the pool before starting the attempt. The [router](../backend/routing.py) evaluates the role, declared context, prices and remaining budget on each request. Store the reservation before dispatch. A legacy scenario design and its source edit share one limit. Provider-reported counts and estimated charges stay nullable. See [M15](M15.md).

## V1 runtime

The API accepts a project specification, plans a small FastAPI application, runs one or two workers and verifies the resulting files in Docker. FastAPI serves the scroll-controlled landing page at / and the local command center at /workspace. The browser polls ordered events and displays generated files only as text. All three reference templates provide the database, routes and basic form. Workers implement the summary and filter expressions. The original task starter also supports bounded file edits.

## Path through a parallel build

```mermaid
flowchart TD
    UI[Local browser] --> API
    CLI[Python demo or HTTP client] --> API[FastAPI]
    API --> S[Run supervisor]
    S --> P[Validate contract and dependency graph]
    P --> A[Python worker • app.py]
    P --> B[JavaScript worker • index.html]
    A --> WA[Git worktree A]
    B --> WB[Git worktree B]
    WA --> I[Validate scope and merge]
    WB --> I
    I --> V[Docker acceptance checks]
    V -->|Repairable failure| R[Edit only the failing owner's file]
    R --> V
    V -->|Passed| Z[Source ZIP and manifest]
    V -->|Infrastructure failure or limit| F[Failed run]
    S <--> DB[(SQLite events and checkpoints)]
    Z --> DB
    A -.-> M[Fixture or configured model]
    B -.-> M
    R -.-> M
```

The planner is deterministic. The specification, entity and endpoints determine a contract revision. Both workers start from the same files. Integration checks the revision, base commit, parent, head and changed path before merging in a fixed order. The single-worker path skips worktrees and performs the two expression tasks sequentially.

## Source map

| File | Responsibility |
|---|---|
| [main.py](../backend/main.py) | Local API, single-run admission, cancellation, explicit resume and artifact access |
| [planning.py](../backend/planning.py) | Pydantic contracts, validated four-node graph and concurrent scheduling |
| [reference.py](../backend/reference.py) | Reference schemas, task prompts, fixture expressions and starter assembly |
| [agent.py](../backend/agent.py) | Dispatch accounting, bounded generation, verification, owner-specific repair and export |
| [profiles.py](../backend/profiles.py), [routing.py](../backend/routing.py), [adapters.py](../backend/adapters.py) | Provider eligibility, ranking, request transport and response limits |
| [context.py](../backend/context.py) | Optional SQLite FTS5 search over current source |
| [workspaces.py](../backend/workspaces.py) | Disposable Git repository, worktrees, commits and integration |
| [sandbox.py](../backend/sandbox.py), [reference checks](../sandbox/check_reference.py) | Fixed Docker commands, failure classification, HTTP tests and Playwright checks |
| [store.py](../backend/store.py), [checkpoints.py](../backend/checkpoints.py) | Transactional SQLite records, content digests and recovery |

## State and persistence

The service uses Python's sqlite3 module with a local database at `.runs/state.sqlite`. One process owns the database. The demo and evaluation scripts create separate working directories. The tables are `projects`, `settings`, `runs`, `events`, `checkpoints` and `bundles`. Tasks and attempts appear in ordered events. Successful status, final event and ZIP commit in one transaction. A stale state transition is rejected.

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    running --> verifying
    verifying --> verifying : targeted repair
    verifying --> succeeded
    queued --> interrupted
    running --> interrupted
    verifying --> interrupted
    interrupted --> queued : explicit resume
    queued --> cancelled
    running --> cancelled
    verifying --> cancelled
    queued --> failed
    running --> failed
    verifying --> failed
```

A shutdown or startup marks unfinished work interrupted. A missing route can also interrupt a run. Cancelled and failed runs stay terminal. A checkpoint contains the owned source after a worker commit or the entire integrated snapshot before verification and after each repair. The same transaction logs its metadata. Resume checks the content hash, size, file ownership and fingerprint of plan, starter and model identity. If the inputs change or a digest fails, both workers and integration are invalidated. Otherwise partial recovery recommits completed files in a fresh workspace. Integrated recovery repeats verification directly. Final success, failure or cancellation removes checkpoints.

## Model requests

The fixed provider remains fixed during repair. Auto routing uses operator profiles to check configuration, capability, context and remaining budget. Ranking favors task strength, lower reservation, lower latency and then stable name. Dispatch events record auto selections and reservations before awaiting I/O. Workers share call and cost counters, reconstructed on resume. Each execution window lasts at most 180 seconds. A reference worker gets one expression request per attempt. The general edit loop supports list, read, write, append, exact edit and fixed checks. The service validates the model output before acting.

The standard context uses the original task prompt. Optional retrieval ranks six-line chunks from the current eligible files using FTS5 BM25 with symbol weighting. Up to 32 literal terms and 32 candidate ranges are considered. Whole excerpts and line headers must fit the byte budget. The index closes after each search. Full context is limited to 32 KiB of eligible source. Tool history is separate.

## Acceptance and release

Git separates changes. Docker isolates generated execution. The runner accepts two source files, sends them over standard input and runs fixed checks in an unprivileged container with no network, a read-only root, temporary storage and resource limits. Reference builds get one CPU, 768 MiB and 45 seconds per check suite. The original starter gets 256 MiB and 20 seconds. Application failures can trigger at most two repairs per worker and four overall. Infrastructure failures stop the run. No generated commands run in the host shell.

After successful verification the API exposes a ZIP with source, setup instructions, dependencies and a manifest. The demo independently compares hashes, replays the downloaded source in a fresh container and saves a Chromium capture. See [installation](INSTALL.md), [runtime options](../README.md) and [limitations](LIMITATIONS.md).
