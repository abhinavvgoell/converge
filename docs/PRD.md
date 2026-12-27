# Product requirements

## V2 requirements

1. Select a local model or connect a provider with a personal API key. Explain where prompts go and when a test can cost money. Require a successful response before reporting a connection.
2. Describe an idea without picking a template. Choose a specific planner model. Show the supported stack, original brief, assumptions, functional requirements, data, API, task dependencies, ownership and checks.
3. Save the design locally, revisit it after a restart, refine the brief into a new revision and download the plan. An invalid response must never replace good work.
4. Approve a saved revision and a named model. Follow progress per file, cancel, return from history and inspect a complete source draft. Keep partial trees private and expose generated code only as text.
5. Execute independent assignments in parallel when selected. Allow explicit role overrides, inspect task progress, reject conflicting merges and resume interrupted work with fresh consent.
6. Offer an explicit offline startup check for complete drafts. Reject unsupported imports, enforce resource limits and keep the latest result separate from verification.
7. Derive a record form test or a bounded API and browser scenario from the approved requirements independently of the implementation. Report failed checks, allow bounded owner-specific repair and withhold the release until a fresh ZIP replay passes. Preserve original drafts and distinguish workflow coverage from overall project correctness.
8. Keep the original starter flow usable offline.
9. Preview verified custom releases in an offline browser. Support browsing release files, an approved single-file change and a reversible version selection. Promote edits only after the saved workflow and archived source pass.
10. For release edits, allow explicit model selection or routing within an approved list. Offer standard excerpts, full context or bounded search. Record source provenance, reservations, missing prices and provider-reported usage alongside verification results.

## V1 baseline

## Workflow

1. User enters title, requirements, data entities, interactions and optional style notes.
2. Converge generates structured plan and contract preview. User may edit requirements and regenerate before execution.
3. Launch creates a run and two parallel implementation tasks when dependencies permit.
4. Progress page displays task graph, status, event timeline, elapsed time, model and token estimates.
5. Integration merges committed patches and checks contract, unit tests, API tests and basic browser flow.
6. Failed application checks trigger bounded repair. A failed run exposes check evidence and withholds downloads.
7. On success the user downloads app source, instructions and verification summary.

## MVP requirements

| ID | Feature | Acceptance |
|---|---|---|
| F01 | Specification form | Required goal, features and entities validated; run stored with immutable snapshot |
| F02 | Plan generator | Valid JSON plan of 3–6 tasks, acyclic dependency graph, explicit owner/file boundaries |
| F03 | Contract artifact | Schema and API operations defined; frontend and backend receive identical revision |
| F04 | Agent runner | Two independent tasks can be in flight; progress persisted with timestamps |
| F05 | Workspace isolation | Separate branches/worktrees; only assigned files changed; committed patches tracked |
| F06 | Integration | Merge in deterministic order; conflicts reported, no silent overwrite |
| F07 | Verification | Commands execute with timeout, exit status and bounded logs; tests tied to requirements |
| F08 | Repair | Failed checks classified; targeted work retried up to 2 times per task |
| F09 | Run controls | Cancel stops new scheduling and terminates running subprocesses; status accurate |
| F10 | Result export | Zip includes source, lock/setup files, run instructions and verification summary |
| F11 | Observability | Event log with agent/task, model calls, elapsed time and reported usage |
| F12 | Provider abstraction | Fake provider and one real model adapter use same interface |
| F13 | Baseline | Same fixture and tool access available to a single coding agent |

## V1 requirements

| ID | Feature | Acceptance |
|---|---|---|
| V01 | Resume | Restart resumes completed artifact graph; interrupted tasks require safe retry |
| V02 | Model routing | Select eligible model by task tag, configured strength, price and budget |
| V03 | Codebase RAG | Retrieve relevant symbols and snippets with file/line provenance and token cap |
| V04 | Dynamic replanning | On incompatible contract or dependency failure produce validated revised plan and mark stale tasks |
| V05 | Evaluation view | Compare success, elapsed time, retries, cost and test outcomes for identical fixtures |

## Interface

Project form, plan preview, run view with task cards and dependency edges, artifact browser, test report, settings for provider and per-run limits. Keep visual design clear and reduce dashboard complexity until run flow works.

## Release criteria

All MVP features pass their acceptance checks. A real provider run passes the independent acceptance suite on three reference specifications. Failed/incomplete results are explicitly labeled. V1 features are separately measured before claiming them.

