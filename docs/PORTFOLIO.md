# Harness | Project summary

## V2 evidence policy

Describe provider tests, plans, generated code and independently verified builds separately. Only claim hosted provider success after a live request, and reserve arbitrary-project generation claims for measured results after M13. See the [V2 gates](ROADMAP.md).

### Demonstrated in M8 through M16

- Implemented session-scoped model selection with five provider options. Verified Ollama locally and tested the four hosted transports with mock HTTP responses.
- Built a brief-to-plan workflow with graph validation, file ownership checks, immutable SQLite revisions and JSON export. Demonstrated a local model revising a community seed library plan after a missing edge case was identified.
- Implemented a coding worker with five scoped file tools and atomic draft storage. Generated a five-file seed library draft with Qwen2.5-Coder 3B. Review identified gaps between frontend requests and backend handlers.
- Built a dependency scheduler with two concurrent coding workers, per-role model selection and SQLite checkpoints. Demonstrated mid-wave recovery in isolated Chromium with mock providers, preserving a completed task and replaying one interrupted request.
- Added a disposable Docker runtime for FastAPI drafts. Tested startup, SQLite writes, offline isolation, unsupported imports, timeout handling and cleanup.
- Implemented verification for record forms and multi-step plan scenarios with API checks, server restart, headless Chromium, bounded file repairs and clean Docker replay of packaged code. Demonstrated a deliberate validation failure and a scoped fix with a mock model.
- On a live local rainfall tracker draft, detected a JSON shape mismatch with Chromium. An earlier release still changed display format on reload. Added a regression test and verified a fresh Qwen2.5-Coder 3B repair with separate decimal inputs.
- Added interactive Docker-isolated Chromium preview, follow-up edits and reversible releases. Verified a local Qwen counter change through browser submission, reload and rollback on a known fixture. See [M14](M14.md).
- Added release-scoped SQLite FTS5 retrieval and budgeted model routing. Measured 31.6% fewer prompt tokens on two local Qwen edits with both verified after a prompt correction. See [M15](M15.md) for earlier failures and limits.
- Built a [paired evaluation](M16.md) of single and parallel generation using two unseen briefs. All four offline controls passed. Independent browser and startup checks blocked all four initial local model builds from release.
- See [M8](M8.md), [M9](M9.md), [M10](M10.md), [M11](M11.md), [M12](M12.md) and [M13](M13.md) for reproduction commands and limits.

### V2 résumé bullets

- Built a FastAPI service that divides approved web app plans between two asynchronous coding workers, checkpoints progress in SQLite and verifies downloadable ZIPs in isolated Docker and Chromium sessions.
- Implemented SQLite FTS5 retrieval for code edits. On two paired local Qwen tasks, retrieval reduced prompt tokens by 31.6% while both edits passed the same checks.
- Designed a reproducible single-worker and parallel build comparison with independent API and browser checks. Diagnosed missing assets and homepage routes after four failed builds. Two builds passed on the same briefs after worker changes.

## V1 evidence

**Python 3.12 · FastAPI · Pydantic · asyncio · Git worktrees · SQLite FTS5 · Docker · Playwright**

Harness coordinates coding workers over a shared API contract. Each worker modifies its assigned file in an isolated worktree. The system validates the merge, runs application checks and sends repairable failures to the responsible worker. It releases a source ZIP only after verification succeeds.

## Résumé bullets

- Built a FastAPI orchestration service with parallel Git worktrees, SQLite restart checkpoints and Docker-based acceptance checks. All 27 local Qwen builds passed across three reference apps, three execution modes and three repeats.
- Implemented SQLite FTS5 code retrieval with file and line references. In a three-app comparison, retrieval used 70.3% fewer prompt tokens than full-file context and passed all three builds.

Use the first bullet for backend roles. For AI engineering roles, include the second with the comparison baseline. The standard short prompts used even fewer tokens on these narrow tasks.

## Interview walkthrough

1. **Show the failure.** Run `.venv\Scripts\python.exe -m scripts.demo --template expense --repair-demo` after [setup](INSTALL.md). The fixture deliberately returns −1 cent for an empty list. The acceptance check expects zero.
2. **Explain ownership.** Point to `plan.json`. The summary belongs to app.py. The other worker owns the category filter in index.html. Integration checks both commits against the same base and contract revision.
3. **Prove the correction.** Find `check_failed`, `repair_applied` and `verified` in `report.json`. Check 19 routes the failure to the backend. Only app.py changes during repair. The full suite runs again and the exported ZIP is replayed in another container.
4. **Explain the tradeoff.** Workers overlapped but the fixed parallel median was 5.656 seconds, compared with 4.755 seconds sequentially. For these tiny expression tasks the extra coordination did not improve total time. A larger workload would require a separate experiment.

## Evidence and wording

| Evidence | What it supports |
|---|---|
| [43-second walkthrough](media/harness-demo.mp4) | Replayed fixture events and the final Chromium capture, with edited timing |
| [Architecture](ARCHITECTURE.md) | Task graph, isolation, verification and restart design |
| [Retrieval comparison](M5.md) | 1,802 vs 6,073 reported input tokens across the final three-app sweep. Standard used 342. |
| [Controlled trials](M6.md) | 27 live builds, timing quartiles and a separate deterministic fault experiment |
| [Limitations](LIMITATIONS.md) | Supported templates, model coverage and operational boundaries |

Describe the earlier V1 trials as template-based builds. V2 supports custom source generation and has separate [release evidence](M16.md). In V1 the workers generate expressions inside predefined apps. The primary trials used one local model, and the routing smoke test exercised two API formats on that model. The recovery comparison used deliberately injected fixture failures.
