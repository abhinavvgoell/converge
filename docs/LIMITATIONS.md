# What this release can demonstrate

## V2 session boundaries

This remains a trusted, single-operator loopback app. Anyone with access to the local API can read project history. Keys live in memory. The tab stores an opaque bearer handle, so keep that tab and the local origin private. Disconnection blocks new selections. An in-flight job keeps the adapter it already selected. Providers can bill probes, plans and builds. Unknown rates exclude a service from capped auto routing. Release edits support an optional estimate limit for fixed and automatic requests. Other manual calls can still incur unbounded provider charges. No persistent credential vault is enabled.

## V2 planning scope

Custom briefs generate plans and downloadable JSON. Approved revisions support unverified source drafts with up to two concurrent assignments. Models can still disagree on interfaces or business rules. A provider may queue simultaneous requests. Resume retries an entire unfinished assignment and keeps the previous call count. An operator can request an [offline startup check](M12.md). The check observes an HTTP 200 response with a text/html content type and at least one byte. It does not validate rendered UI, route contracts, data persistence or requirements. The import scan covers static imports and cannot enforce a Python security boundary. Docker supplies process isolation. [M13](M13.md) checks a record form or one bounded plan scenario and gates downloadable releases on a clean replay. Plan scenarios use model-proposed examples. Mapping every criterion to a request can still miss a business rule. A visible label can match unrelated page content. A verified result is limited to the tested inputs and actions. Other screens, edge cases, code quality and security remain unverified. [Preview](M14.md) shows interactive snapshots of a verified release. It expires after a minute idle or five minutes total. Edits target one file and reuse one saved workflow. A passing check can miss unrelated regressions. [Edit retrieval](M15.md) uses lexical matching and can omit an important dependency. Context limits use conservative byte estimates. Only providers with known prices are eligible under a reservation limit. Reported usage can be incomplete. Cost estimates cannot guarantee an invoice amount. The supported stack is fixed. Structural validation cannot detect every omitted feature, invented requirement or unsuitable design. Review the tasks, assumptions and checks. A compact retry uses a server-defined layout. A revised brief is a complete replacement input. No earlier model conversation is sent.

## V2 generation reliability

The [M16 evaluation](M16.md) used two unseen briefs with fixed designs. The local 3B model wrote all eight files across four builds. Neither mode produced a verified ZIP on the first sweep. Check the generated interface, run the independent workflow and inspect the first failure before requesting repairs. A successful workflow only covers the specified examples. After worker changes, two builds passed on the same tasks. A single trial per condition on familiar briefs cannot predict performance on a new idea.

The [M18 model comparison](M18.md) also saw a parallel 7B generation time out on a CPU-only host. When Ollama runs a single inference at a time, requests from concurrent workers can queue inside the model service. There is a 240-second local request timeout. [M19](M19.md) prevents sibling draft workers from queuing at the same loopback port. A slow individual request, unrelated clients or a proxy forwarding multiple ports to one server can still cause a timeout. The policy assumes a single slot even if a local server supports more.

## V1 build scope

Converge runs locally for one operator. A good demonstration follows one small project through a shared contract, parallel Git worktrees, a failed check, an owner-specific repair and verified export. The [video](media/harness-demo.mp4) uses deterministic fixtures. The [benchmark](M6.md) used live local inference.

## Product scope

- Todo, Expense Tracker and Inventory Tracker use prewritten FastAPI, SQLite and HTML templates. A worker fills a Python summary expression and another fills a JavaScript filter. The goal is stored with the specification. Changing its wording cannot add arbitrary features or routes to these templates.
- A deterministic planner builds a fixed four-node graph. Execution can be sequential or use two parallel workers. There is no dynamic team sizing, free-form project decomposition or support for additional stacks.
- The original task starter allows more general edits to two files. Its acceptance suite checks specific behavior. A green result cannot establish every natural-language requirement. Only the three reference templates have the full Chromium workflow.
- The workspace at `/workspace` uses the local FastAPI service. It displays source as text and exports verified ZIPs. Generated apps run in isolated verification containers. Server defaults require a restart to change. Session models can be connected and removed from Models without restarting.

## What the measurements support

| Question | Observation | Boundary |
|---|---|---|
| Did parallelism save time? | The single-worker median was 4.755 s versus 5.656 s in fixed parallel mode. | Worker activity overlapped. The comparison includes Git overhead and browser checks on one machine. |
| Did routing improve quality? | One smoke build exercised both adapter formats against the same local model. | The 27 primary trials kept the provider fixed. No hosted vendor comparison or routing advantage was measured. |
| Did repairs work? | In paired fixture tests, three injected summary errors were corrected. With repairs disabled, all three downloads were blocked. | The fixture already knows the correct expression. None of the 27 live builds required repair. |
| Did retrieval help? | On the final three-app sweep, retrieval used 1,802 prompt tokens versus 6,073 for full files and 342 for standard prompts. | The initial source prompts failed. The revised prompts were developed on these tasks. Results on unseen repositories remain unknown. |

The [M5 report](M5.md) records prompt failures and the revised sweep. The [M6 report](M6.md) lists every trial and timing quartiles. Repeated runs of three related templates measure repeatability on a small suite. They are insufficient to estimate performance on arbitrary projects.

## Operational boundaries

- One process owns each SQLite database and admits one active run. Bind the API to loopback. It has no multi-user authentication, tenant isolation, remote queue or production deployment workflow.
- Restart recovery reuses validated snapshots. In-flight model requests may have been billed. The supervisor retains reservations and call counts, but an unfinished task starts over. A changed plan, starter or model identity can invalidate completed work.
- Auto routing uses declared capabilities, prices and latency estimates. Configuration readiness does not confirm endpoint health. Neither token estimates nor reservations guarantee an invoice limit. The app does not calculate billing.
- Docker limits generated execution. Review untrusted exports in isolation. The test runner cannot establish that generated code is safe for deployment. Versioned Python requirements coexist with mutable container base tags and OS package repositories.
- Keep working directories, ZIPs, traces, credentials and model inputs private. Remote models can receive source and history. See [reuse terms](REUSE.md) before sharing any code.
