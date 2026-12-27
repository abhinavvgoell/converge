# Implementation roadmap

## V3 · Reliability

Keep the current stack, model connections and verification budget. Start with the failure modes from M16 before expanding scope.

| Milestone | Deliverable | Exit gate |
|---|---|---|
| [M17 · Targeted repairs ✓](M17.md) | Guide existing plan repairs with approved requirements and failure categories while protecting examples | Demonstrate one backend and one browser fault with a single repair each. Verify immutable drafts, clean ZIP replay and failed repair limits. Record a separate local model run. |
| [M18 · Local model comparison ✓](M18.md) | Compare Qwen2.5-Coder 3B and 7B on two new approved designs | Freeze cases before inference. Compare first-pass and verified ZIP outcomes under equal budgets, including one optional repair. Publish timings and limitations. |
| [M19 · Local scheduling ✓](M19.md) | Queue draft workers sharing a single local inference port before dispatch | Verify that queued work reserves no calls, independent endpoints overlap, cancellation and recovery preserve the contract, and repeat the M18 shelf test on 7B. |

## V2 · From an idea to a verified web app

Build one local, single-operator workflow. First support FastAPI, SQLite and plain HTML/CSS/JavaScript. An idea defines behavior and file structure. Keep V1 starter runs as a regression suite. An approved design, generated code and a verified app are three distinct outcomes.

| Milestone | Deliverable | Exit gate |
|---|---|---|
| [M8 · Connections ✓](M8.md) | Browser session model management, existing server adapters, local Ollama, GPT, Claude, DeepSeek and Gemini | Test, select and disconnect a model. Exercise local inference, reject malformed replies and prove keys stay out of persistence and responses. |
| [M9 · Idea planner ✓](M9.md) | Prompt, architecture, features, interfaces, task dependencies, file ownership, acceptance criteria and revisions | Save and reopen plans from unfamiliar ideas. Block unsafe paths, invalid graphs and accidental execution. |
| [M10 · Coding tools ✓](M10.md) | Controlled multi-file read, edit, create, list and search against one saved plan | A single worker writes a new small application in an isolated tree. Reject escapes, symlinks and oversized edits. |
| [M11 · Orchestration ✓](M11.md) | Dependency scheduler, role assignments, shared contracts, optional per-role model choices and restartable snapshots | Prove parallel work on disjoint files, detect conflicts and resume unfinished tasks. |
| [M12 · Execution ✓](M12.md) | Bounded FastAPI runtime, approved dependency set and offline sandbox | Boot a new app and prove isolation, timeout, cleanup and dependency rejection. |
| [M13 · Verification ✓](M13.md) | Record form and multi-step plan checks, targeted repair and source release | Fail a deliberately broken behavior, repair it and replay the exported ZIP with tests protected from workers. |
| [M14 · Preview and iteration ✓](M14.md) | Isolated preview, source tree and follow-up chat | Change one feature, preserve earlier behavior, roll back and prevent preview access to the control plane. |
| [M15 · Retrieval and routing ✓](M15.md) | Multi-file memory, provenance, provider budgets and routing measurements | Compare retrieved and full context on the same changes. Report failures, token usage and unknown costs. |
| [M16 · Evaluation and release ✓](M16.md) | Fresh-install demo, documentation and held-out benchmark | Compare single and parallel builds on unseen briefs. Publish reproducible results privately with limitations. |

After M16, reassess React, more runtimes and imports of existing repositories against measured demand. Keep credentials session-only until optional OS vault storage has an explicit design. No production hosting or arbitrary shell access.

See [V2 product scope](PRD.md), [architecture](ARCHITECTURE.md), [ordered tasks](BACKLOG.md) and [decisions](DECISIONS.md).

## V1 · Historical schedule

Aiming for an 8–10 week part-time build (rough estimate, 8–12 hours/week). Gates matter more than dates. Avoid app UI polish before working orchestration.

| Milestone | Suggested time | Deliverable and exit gate |
|---|---|---|
| M0 Foundation | Week 1 | Initialize Git, install dependencies, local API health, mock provider, known starter template; fixture test passes |
| M1 Vertical slice | Week 2 | Single-agent run writes a small app, sandbox executes checks, status and logs persisted; fixture and real smoke test |
| M2 Contract + parallel workers | Weeks 3–4 | Plan validation, DAG scheduler, two concurrent Git worktrees, shared contract; demonstrate overlapping tasks and successful deterministic merge |
| M3 Integration and repair | Week 5 | Test gate, failure classifier and targeted repair; reproduce a deliberately broken integration and recover |
| M4 API MVP | Week 6 | Project API, plan preview, events, cancellation, artifact export and three reference builds with real models. Dashboard deferred by request. |
| M5 Resilience and retrieval | Week 7 | Restart recovery, FTS5 code search, bounded context; deliberate interruptions and retrieval fixture pass |
| M6 Routing and experiments | Weeks 8–9 | Configurable second provider, task-fit routing, baseline comparison scripts; publish measured raw results |
| M7 Release | Week 10 | Installation guide, demo recording, benchmark analysis, architecture and limitations; clean clone reproduces demo and mock test suite |

## Phase detail

M0: Set up Python venv, Node frontend, lint/test commands, env example, .gitignore, SQLite schema and sandbox proof. Prepare one starter with FastAPI/SQLite and static UI, pinned deps. Keep mock output deterministic.

M1: Request schema, provider interface, agent loop, artifacts/events, command timeout, single-agent baseline. Validate vertical path before concurrency.

M2: Planner structured outputs, DAG validation, contract schema, scoped worktrees, branch manifests, scheduler and integration worker. Backend/API tasks and frontend tasks reference same contract.

M3: Add independently authored acceptance fixtures, failure classification, bounded repair, cancellation and audit logs. Verify negative cases including invalid plan, forbidden file, merge conflict and timeout.

M4 uses the API and demo command for creation, persisted events, ZIP export, verification and usage. Demonstrate Todo, Expense Tracker and Inventory Tracker. Keep the dashboard and form design open for later direction.

M5 completed with explicit resume, contract invalidation and bounded FTS5 retrieval. See the [restart tests and context measurements](M5.md). Replanning is limited to recompiling the saved specification on resume.

M6 completed with Chat Completions and Messages adapters, profile-based routing, shared cost reservations and a seeded benchmark. [Individual measurements and limitations](M6.md) cover all three modes.

M7 completed for the backend. The [v0.1.0 release notes](M7.md) cover the recorded demo, screenshots, clean installation and regression checks. The project form and dashboard were deferred to the post-release frontend.

## Post-release frontend

T37 completed the local landing page, project form, plan review and multi-agent workspace. [Verification notes](UI_DESIGN.md) cover project and run discovery, real events, cancellation, fixture export and opt-in local model builds.

## Scope guardrail

If M4 slips, freeze new features, fix its blocking checks and release MVP. V1 enhancements may be omitted with a recorded limitation. Choose a single provider and two workers if costs/time are tight. No distributed orchestration or model training until measured need.

## Definition of done

Feature runs from normal entry point, validated success and failure behavior, acceptance evidence captured, docs updated where behavior changed, no secrets or generated runtime files committed. A milestone is complete only after all gate checks run successfully.
