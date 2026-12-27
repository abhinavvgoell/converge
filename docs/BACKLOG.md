# Development backlog

## V3 · Reliability

- [x] T49 · [M17 evidence](M17.md). Direct plan repairs to the responsible file with safe diagnostic context. Exercise API rejection and browser display failures, check protected examples, enforce existing limits and record local model results.
- [x] T50 · [M18 evidence](M18.md). Compare local 3B and 7B generation on unseen briefs with fixed plan scenarios, identical limits, offline controls and downloaded archive replay.
- [x] T51 · [M19 evidence](M19.md). Avoid competing calls on a single local port while preserving parallel snapshots, deadlines and budget accounting. Test mixed providers, interruption and the M18 timeout case.

## V2 · Ordered work

- [x] T38 · [M8 evidence](M8.md). Accept session credentials for four fixed hosted services and a keyless local Ollama model. Test remote request shapes with mocks, isolation, redaction, expiry and removal.
- [x] T39 · [M8 evidence](M8.md). Connect Models and run settings. Verify a real local probe and reference build. Preserve environment configuration and offline runs.
- [x] T40 · [M9 evidence](M9.md). Generate a typed plan from a free-form brief, validate scope, dependencies and file ownership, persist only valid revisions and test failures.
- [x] T41 · [M9 evidence](M9.md). Show the plan, edit the brief and regenerate, reopen history and export JSON. Exercise a new idea with a local model.
- [x] T42 · [M10 evidence](M10.md). Generate a scoped file tree from an approved plan and test all filesystem boundaries.
- [x] T43 · [M11 evidence](M11.md). Execute dependency waves with isolated workers, optional manual model assignments, merge checks and recovery.
- [x] T44 · [M12 evidence](M12.md). Boot the generated tree in a bounded sandbox using approved dependencies.
- [x] T45 · [M13 evidence](M13.md). Demonstrate protected requirement tests, owner-specific repair and verified export.
- [x] T45a · [M13 follow-up evidence](M13.md#t45a-follow-up-evidence). Reject inconsistent reloads, verify non-list workflows and replay their releases.
- [x] T46 · [M14 evidence](M14.md). Isolate preview and validate a reversible conversational edit.
- [x] T47 · [M15 evidence](M15.md). Measure retrieval and model routing on paired tasks under limits.
- [x] T48 · [M16 evidence](M16.md). Reproduce held-out results and document a clean installation.

## V1 · Completed work

Use IDs in commits and progress notes. Check boxes only when acceptance evidence is saved. Tasks are ordered, dependencies point to earlier tasks.

## M0 — verified

Six pytest checks passed with TEST_DOCKER=1, including CRUD, network isolation and timeout. Ruff passed. Uvicorn returned HTTP 200 for /health. Starlette reports a test client deprecation warning for httpx. See README for reproduction.

- [x] T01 Initialize Git, ignore .env, generated workspaces and DB; README setup with exact local commands.
- [x] T02 FastAPI app, Pydantic schemas, pytest smoke; /health returns status.
- [x] T03 SQLite state/event store; test ordered event read and atomic state/event transaction.
- [x] T04 Starter app; independently launch and test CRUD.
- [x] T05 Fake model adapter; reproducible structured plan and tool calls.
- [x] T06 Sandbox proof; allowed command exits, timeout terminates, traversal rejected, no secrets.

## M1 — verified

- [x] T07 Spec/run API and lifecycle; invalid transitions return 409.
- [x] T08 Tool execution loop with schema validation, path scope, attempt limits.
- [x] T09 Implement one real model provider; opt-in live smoke with recorded usage.
- [x] T10 Source manifest and single-agent baseline; export a runnable app.
- [x] T11 Persist all run events and verification results; test restart labeling.

Verified with pytest and TEST_DOCKER=1, TEST_LIVE=1 using local llama.cpp and Qwen2.5-Coder-0.5B-Instruct Q4_K_M. The live heading edit used 293 prompt and 41 completion tokens. A separate live run added GET /summary using 283 prompt and 42 completion tokens. Its downloaded source passed additional Docker HTTP checks for counts 0 and 1 before and after inserting a task. These narrow smoke runs establish plumbing only. See README for reproduction.

## M2 — verified

26 tests passed with TEST_LIVE and TEST_DOCKER set to 1. The fixture showed 266 ms of worker overlap. A separate live Study run on local Qwen with two slots recorded backend 813–2563 ms and frontend 922–2766 ms, for 1641 ms overlap. Integration started at 2766 ms. The merged ZIP passed CRUD and summary checks. The first model setup timed out and an early frontend edit missed its target. The successful run used --load-mode none -np 2, explicit heading markup and a shared refresh binding. The planner supports a fixed task-count template.

- [x] T12 Planner and contract schema; malformed/cyclic graph rejected.
- [x] T13 DAG scheduler; ready tasks overlap, dependent waits, failed node blocks descendants.
- [x] T14 Git workspace manager; branches isolated, patch base and scope verified.
- [x] T15 Backend and frontend worker prompts; contract revision matches both.
- [x] T16 Integrator merges clean commits, detects conflicts with no partial success.
- [x] T17 End-to-end two-agent fixture; overlap evidenced by timestamps.

## M3 — verified

38 pytest checks passed with TEST_DOCKER, TEST_LIVE and TEST_LIVE_REPAIR enabled. Docker rejected a fixed count of 99. Local Qwen repaired the supplied broken backend in one call (94 prompt and 39 completion tokens). The fixture integration test regenerated the backend only. A separate live two-worker Study build passed. Cancellation tests checked container removal and blocked merge publication. See README for test commands.

- [x] T18 Independent acceptance tests mapped to requirements.
- [x] T19 Classify failures by check and owner; preserve logs.
- [x] T20 Bounded repair loop; injected API mismatch repaired or correctly failed.
- [x] T21 Cancellation and timeout; validate no orphan subprocesses or post-cancel merges.
- [x] T22 Budget and retry limits; report estimated versus billed/returned usage.

## M4 — API release verified

- [ ] T23 Deferred by request. React spec form and plan preview.
- [ ] T24 Deferred by request. Run dashboard and graph visualization.
- [x] T25 Artifact API. test_artifact_api validates JSON previews against all five ZIP entries and checks credential exclusion. Failed runs return 409.
- [x] T26 Three live reference projects passed acceptance checks and ZIP replay. The demo records a plan, report, ZIP and screenshot per app in the ignored .runs directory.
- [x] T27 Fresh local clone of d4b12f1, new Python environment, pip check, both Docker images rebuilt and all three fixture ZIPs verified. See [M4 notes](M4.md).

## M5 — recovery and retrieval verified

- [x] T28 Resume interrupted project runs. test_resume_partial_build restored one committed worker, retried the other and passed Docker verification with three dispatches including the interrupted call.
- [x] T29 SQLite FTS5 retrieval with file and line references. Six tests in test_context.py cover symbol ranking, source isolation, Unicode budgets, live prompt construction for all templates and edits between calls.
- [x] T30 test_restart_during_checks changes the planner contract between two API lifetimes. Both workers and integration are invalidated and rebuilt. The same test covers corrupted and unchanged snapshots.
- [x] T31 [First-pass comparison](M5.md) for all three reference builds. The final live sweep measured 342 standard, 6,073 full and 1,802 retrieval prompt tokens. First-pass counts were 3/3, 1/3 and 3/3 respectively.

## M6 — routing and evaluation verified

- [x] T32 Messages adapter, capability profiles and GET /models. The transport tests and a local Qwen Todo build using /v1/messages passed with Docker and Chromium. Hosted Anthropic service untested.
- [x] T33 Profile-based routing with context checks, cost reservations and restart accounting. test_routing.py covers role and repair selection, missing pricing, budget limits and a verified dual-protocol Todo build on the same local Qwen weights.
- [x] T34 scripts.benchmark produces settings, JSONL trials and summary statistics. Nine fixture builds passed with Docker and Chromium. Tests cover a seeded 27-run schedule and an injected verification failure across all three modes.
- [x] T35 [27 local model trials](M6.md) passed. Single-worker median was 4,755 ms. Six additional fixture builds tested an injected summary error with and without repair. Findings and limitations recorded.

## M7 — private backend release verified

- [x] T36 [Release evidence](M7.md), [demo recording](media/harness-demo.mp4), [limitations](LIMITATIONS.md) and [résumé bullets](PORTFOLIO.md). Fresh GitHub clone passed 75 tests with all opt-ins and replayed all three app exports in both fixture and live modes.

## Local frontend

- [x] T37 Landing page and command center. [Verification notes](UI_DESIGN.md) cover project discovery, plan review, fixture and local model execution, cancellation, read-only source and ZIP downloads. See backend/tests/test_workspace.py for entry point, history and plan-to-export tests.

## Deferred ideas

Learning-based routing via contextual bandit after adequate task traces, embeddings retrieval if FTS5 underperforms, more app stacks, remote workers, collaborative users. Re-evaluate independently after V1.
