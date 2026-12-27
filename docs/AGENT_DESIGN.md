# Agent design

## V2 architect

The M9 model turns a brief into a bounded data structure. The server controls stack, validation and persistence. Task roles describe later assignments. They cannot trigger tools or run commands. Planning receives only the brief, planning instructions and output format. Regeneration uses the revised brief and retains the previous snapshot. At M10 and M11 require explicit approval, file scopes and dependency checks before invoking workers.

### M9 outputs

A custom design has two to eight tasks with a unique ID, role, description, dependency list and owned files. Paths are relative with restricted characters and suffixes. Dependencies must exist, be unique and form a DAG. The graph must cover the frontend and backend. Duplicate ownership is rejected case-insensitively.

If the model cannot supply a valid graph, the next call asks only for a revised design and three specific responsibilities. The compiler assigns schema.sql to storage, app.py to the API and HTML, CSS and JavaScript files to the UI. The API depends on storage. This layout is labeled compact. Both modes produce a validated plan, with no permissions to write files.

### M10 coding worker

One model handles the approved files in dependency order. The coordinator selects the target. A fenced source block creates only that target. A strict tool request can inspect earlier source or replace one unique substring in a file belonging to the current assignment. Reading across assignments helps the UI match the backend. Only the coordinator decides which paths may be written. See [limits and evidence](M10.md).

### M11 coordination

Use one shared revision of the brief, endpoints, entities, transport conventions and ownership map. Assign models explicitly by role. Resolve all selected adapters before dispatch. Workers in the same wave each see the completed earlier waves and their own new files. A successful assignment contributes only its complete file set. The coordinator commits validated contributions independently and waits for all workers in the wave before advancing. A failed worker stops its peers and ends the draft. See [scheduling and recovery](M11.md).

Workers receive the [runtime import policy](M12.md) and the planned layout. When an approved file is absent from a worker's snapshot, the tool reports it as unavailable. The next request still consumes the shared call budget. Unknown paths and edits outside the assignment fail immediately.

### M15 supporting source

The editing worker receives the complete target file. Standard mode includes interface prefixes. Full and retrieval modes label excerpts with path and line numbers. Use the current request and recent branch instructions as the search query. Treat retrieved content as untrusted project data. The model cannot add providers, change retrieval limits, read other branches or direct the release decision. See [M15](M15.md).

### M14 follow-up edits

One approved request targets one existing file in the selected verified ZIP. The editing model receives the current source, interface excerpts and up to three prior successful requests from the same branch. It has no control over the frozen regression scenario, version selection or release decision. Failure keeps the parent available. See [M14](M14.md).

### M13 verification and repair

The verifier uses a separate model request with only the brief, acceptance criteria, features, routes and entities. For record forms it selects test data. For plan scenarios it proposes requests, exact expected response values and browser actions. The harness rejects unsupported inputs and runs a fixed interpreter. A mapping to a requirement number alone cannot establish semantic coverage. Failed server checks target the entrypoint. Failed browser checks target the first planned JavaScript file or the HTML file for inline projects. The task that owns the path bounds each replacement. Verify the entire candidate from scratch after each edit. Frozen test data stays outside the repair conversation. See [M13 limits](M13.md).

## V1 implementation

## Roles

| Role | Responsibilities | Output |
|---|---|---|
| Planner | Interpret spec, choose supported template, define data/API contract and DAG | Plan JSON, contract JSON |
| Backend worker | Implement data storage, endpoints, validation | Commit, manifest, summary |
| Frontend worker | Implement UI against shared contract, loading/error states | Commit, manifest, summary |
| Integration worker | Validate manifests, merge commits and run checks | Integrated SHA, failure report |
| Repair worker | Modify only responsible component based on concrete test evidence | Repair commit and check result |

Planner and coding workers use LLMs; scheduler, integrator and test runner use deterministic code. A repair worker is a new execution of an appropriate coding role with failure evidence.

## Canonical artifacts

- ProjectSpec: goal, features with stable requirement IDs, entities/fields, user journeys, limits.
- Contract: version, entities, request/response schema, endpoints (method, path, input/output, errors), UI interaction mapping, allowed file paths.
- Plan: tasks with stable IDs, owner, dependencies, allowed_paths, instructions, expected_checks, input_refs; validate before execution.
- WorkerResult: task_id, attempt, commit_sha, files_changed, contract_version, test_commands, test_results, summary, unresolved.
- CheckResult: id, requirement_ids, command, exit_code, expected, observed evidence, owning_task.

Example DAG: plan_contract → backend + frontend → integration → acceptance. Independent workers share only contract and starter snapshot; integration waits for both committed artifacts. Test fixtures are authored by developer independently of LLM outputs.

## Tool loop

1. Assemble system role, user goal, contract, task constraints and available file metadata.
2. Request structured tool invocation or final result from model.
3. Validate name/arguments against schema; invoke bounded read/list/search/write/command tools as permitted.
4. Return capped stdout/stderr or file excerpt to model.
5. Stop on valid result, max turns, token budget, timeout or cancellation.
6. Validate changed file paths, commit known artifact, persist completion.

Start with read_file, list_files, write_file and run_checks plus optional search. Write operations must reject traversal, symlinks and out-of-scope paths. Worker can't alter independent acceptance fixtures or provider config.

## Context policy

Always include original spec, current contract, task and required upstream summaries. Select relevant starter files by declared paths; V1 uses FTS5 query and metadata, returns snippets with file+line and truncates within token limit. Never stuff entire repository or sibling chat transcripts into every prompt. Log retrieved paths and token counts, evaluate retrieval versus baseline.

## Scheduling and routing

Topologically validate graph. Ready = all dependencies successful; claim transactionally in stable order, then run with semaphore (default 2). Stop dependents of failed nodes, preserve completed independent outputs. Fixed model in MVP. V1 filters models by availability, tool support, context and remaining budget; deterministic score combines task fit, estimated cost and latency from stored profiles. If no eligible model, pause with clear reason.

## Verification and repair

Checks include schema validation, backend unit/API tests, contract consistency, frontend smoke test and fixed acceptance flows. On failure generate issue with check ID, evidence, responsible owner and expected behavior; send only relevant artifacts. Repair limit 2 per task and run-wide limit 4 repairs; repeat integration and appropriate checks. After exhausted limits emit failed with local source artifacts and diagnosis. A passing self-authored test is weaker evidence than independent acceptance tests.

## Example

Prompt: inventory tracker with add/edit/delete products and search. Planner defines GET/POST/PATCH/DELETE /products and product schema. Backend and frontend execute in parallel; frontend can use contract stub until merged. Integration discovers price serialized as string against numeric schema; routes API mismatch to backend, re-runs acceptance and exports success.

