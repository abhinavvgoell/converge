# Evaluation plan

## V2 gates

Use mocked adapters for repeatable protocol and malformed-plan tests. Separate local model observations from hosted tests. Count invalid responses and retries. Test distinct briefs outside the starter set and inspect whether the proposed features and checks actually address them. A structurally valid plan provides no evidence of runtime correctness. At M16 freeze unseen tasks and a common budget before comparing verified outcomes.

### Current V2 coverage

[Connection tests](M8.md) use mock hosted responses, session isolation checks and a real local starter build. [Plan tests](M9.md) cover graph validation, persistence, revision failure and real local inference. [Draft tests](M10.md) cover file scope, provider truncation, bounded generation and recovery. The community seed library was inspected in Chrome and a pottery reservation brief was used for a separate local smoke test. Exclude both examples from the M16 held-out set. Record generation, syntax, launch and acceptance outcomes separately.

[M11 orchestration tests](M11.md) use an asynchronous barrier to distinguish overlapping requests from sequential dispatch. A separate live local test checks two generated files. Inference parallelism, speedup and functional correctness require separate measurements.

[M12 startup tests](M12.md) use an isolated FastAPI and SQLite example plus deliberately broken drafts. Record import rejection, startup, homepage response and feature correctness separately. Exclude the rainfall example from held-out evaluation.

[M13](M13.md) separates failures in test design, HTTP behavior, server restart, browser interaction and archive replay. A fixed driver checks form behavior. For plan scenarios the model also proposes expected results. Evaluate the quality of those expectations separately from the execution outcome. Exclude development fixtures for observations, rainfall, the seed library and the calculator from held-out evaluation. Record first-pass and repaired results separately.

[M15](M15.md) compares the same two follow-up changes from one frozen release in full and retrieved modes. Compare provider-reported input tokens within automatic routing. Compare fixed and automatic selection separately with retrieval held constant. Count rejected edits and check that the feature updates on new data. These are development tasks. Exclude the observation counter and latest-reading edit from M16.

[M16](M16.md) froze two briefs, plans, expected outputs and budgets before running the local model. The first sweep used a single trial per condition, reversed mode order on the second brief and counted every failure. The [driver](../scripts/heldout.py) records build timing and API request overlap separately from sandbox verification. A successful release requires a third run from the downloaded ZIP. Keep raw results and generated projects in ignored local directories.

[M17](M17.md) uses the familiar M16 fixtures for controlled repairs. Compare the failing check, owner, retry, replay and downloaded archive. Report local model failures and retries separately from the M16 first-pass comparison.

[M18](M18.md) compares local models with scheduling fixed to parallel workers. The first workflow and the final downloaded ZIP are scored separately. The same approved model gets up to one repair. Record the size, model ID, generation time and verification time for each condition. The connection probe is excluded and the plans and checks are supplied in advance.

[M19](M19.md) repeats the M18 parallel 7B shelf task with local dispatch limited to one assignment at a time. Match the saved plan and scenario fingerprints, confirm that the request intervals do not overlap and verify the downloaded archive. Keep this familiar-task replay separate from the original comparison.

## V1 evaluation

## Hypotheses

H1: Parallel independent implementation reduces wall-clock time versus a single agent on sufficiently separable tasks. H2: Structured contracts and targeted repair increase integrated acceptance pass rate versus static parallel execution. H3: Retrieval reduces context tokens without materially reducing acceptance success. These are hypotheses to test.

## Fixtures

Three MVP specifications (create fixture files during M0/M3): Todo (CRUD, filtering and persistence), Expense Tracker (categories, totals, validation), Inventory Tracker (stock updates, search, low-stock indicator). Add 3–5 variants after initial success. Each has neutral requirements, same starter, externally authored acceptance script and required data assertions. Keep acceptance checks outside worker write scope.

## Experimental modes

A: single coding agent with same model, template, tools and token budget.
B: static two-agent execution with shared user spec, fixed decomposition and integration/test gate.
C: contract-aware DAG plus targeted repair, same two workers and budget.
D (optional): C with retrieval or adaptive model routing; vary one feature at a time.

Run at least three independent repetitions per fixture/condition where affordable (27 primary runs for 3 fixtures × 3 modes × 3 repeats). Start with 1 repetition for smoke; increase if budget permits. Randomize order, hold model versions, provider settings, resource limits, starter revision and timeout fixed. Use separate fresh workspaces. Record model/provider changes and rate limits. Treat synthetic provider runs as infrastructure checks, not quality benchmarks.

## Metrics

- Completion success: independent acceptance suite fully passes before budget/deadline.
- Test pass fraction: passed / required assertions.
- Wall clock: run start to terminal, include planning, integration and repair.
- Concurrent overlap: intersection of worker execution intervals.
- Usage: provider-reported input/output/cache tokens and configured estimate; never imply exact bill.
- Retries, failures by class, merge conflicts, cancelled and recovered runs.
- Recovery rate: successful reruns / injected repairable failures.
- Retrieval: context tokens, retrieved file relevance (small manually labeled set), acceptance outcomes.

## Data schema

run_id, fixture_id, trial, mode, model_ids, starter_sha, contract_revision, seed_if_supported, timestamp, duration_ms, status, assertions_total, assertions_passed, input_tokens, output_tokens, estimated_usd, estimate_rate_date, merge_conflicts, retries, repairs, worker_overlap_ms, error_kind, artifact_sha. Null unknown fields; do not substitute zero.

Report individual trials and median/IQR for time/cost, success counts with denominator, representative failure cases. Include unsuccessful runs in outcomes. Clearly flag small sample and provider nondeterminism. Reproduce with documented commands and config without credentials.

## M6 implementation

Use the [local model setup](../README.md) for live tests. With Docker and the browser image available, run the fixture sweep first.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark
.venv\Scripts\python.exe -m scripts.benchmark --provider live --repeats 3 --seed 610
```

The fixture command runs nine builds. The second runs 27 using the configured Chat Completions endpoint. Choose `--provider messages` for a separate Messages experiment. A live sweep can send project data and incur charges. Each build has a six-call ceiling. The repeat count accepts 1–10. The seed determines scheduling order only.

| Label | Work assignment | Repairs |
|---|---|---|
| single | One worker, two sequential expression calls | Disabled |
| parallel | Two fixed worker assignments in isolated Git worktrees | Disabled |
| parallel_repair | Same two workers with targeted verification feedback | Up to four total and two per worker |

All conditions use the same validated template, provider, standard context, output allowance, timeout and independent browser verification. The two parallel modes share a contract and integration logic. This comparison measures scheduling overhead and whether allowing repair helps. It cannot isolate the value of the contract itself. The single worker makes two separate model requests with no shared prompt history, matching the expression tasks of the two workers. The maximum call budget is shared across workers. Only the repair condition can use spare calls after both initial replies.

Each command creates its own database under `.runs/benchmark-*`. `settings.json` records the options and `trials.jsonl` appends one row per terminal run. `summary.json` includes successes over all trials and inclusive quartiles for elapsed time and worker overlap. Timing starts just before submitting the run and ends at terminal status polling, with 50 ms polling intervals. It includes planning, Git setup where applicable, verification and any repairs. Project creation and ZIP download are outside the timer. Overlap measures worker lifetimes, including Git operations. Single-worker overlap is null.

All unsuccessful builds remain in the denominator. The sandbox returns a single acceptance outcome and first failure code. Individual assertion counts, unspecified pricing and unavailable or incomplete token counts are null. The reference path has no transport retries. It records repair attempts separately. Local evidence includes hashes of the starter, approved contract and exported ZIP. A fresh ZIP carries that run's ID, so identical generated sources can have different ZIP hashes. Keep databases and raw run logs private.

## Portfolio evidence

- Architecture diagram and trace video showing contract, two workers and repair.
- Raw CSV/JSON results and fixture versions; plots showing quality, speed and cost.
- Explicit tradeoffs and limitations (small scope, provider variance, cost).
- [Résumé bullets and demonstration notes](PORTFOLIO.md) use the M5 and M6 measurements. Pricing and dollar savings remain unmeasured.

