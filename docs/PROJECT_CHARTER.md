# Project charter

## V2 direction

Let one developer describe an original web app, review a model-generated design and eventually receive a verified source tree. Success requires traceability from the brief through task ownership to independent checks. Start with a single stack and explicit local or hosted model choice. M8 and M9 establish connections and planning. Later gates cover execution and release. The [roadmap](ROADMAP.md) defines the boundaries.

## V1 baseline

## Product

Converge converts a structured web application idea into a source tree and verified local build by coordinating independently executing coding agents.

## Why build it

Role prompting and parallel chat are widely available. Converge focuses on executable software delivery: machine-readable contracts, concurrent implementation, controlled merging and evidence-driven repairs. We will quantify the consequences of those decisions.

## User and use case

A developer or student enters a small application specification (features, fields, user flows, constraints). The system proposes an architecture and task plan, builds it, then exports a runnable project, logs and verification report.

## Scope

MVP supports single-user CRUD-style web apps on FastAPI, SQLite, HTML/CSS/JS with a predefined starter. A planner creates one shared interface contract. Two implementation agents work in isolated Git worktrees. An integration worker merges changes, runs independent acceptance checks and routes failures to responsible agents. The system persists run state and provides a live run UI.

V1 adds a second model provider, codebase retrieval, configurable agent count (up to three concurrent), cost-aware routing and resume from completed steps. These are scheduled after MVP.

Post-V1 research: learning-based model routing from benchmark traces, broader stacks and advanced policy optimization. Revisit these only after the baseline has results.

## Success conditions

- A user creates and completes three distinct reference apps with real LLM calls.
- Trace demonstrates overlapping implementation tasks, committed isolated work, dependency validation and a repairable integration failure.
- Each successful run satisfies independent hidden acceptance tests and exports a runnable source bundle with instructions.
- The platform handles a planning error, a tool timeout and a forced process interruption with clear terminal or recoverable state.
- Reproducible evaluation compares an equivalent single-agent baseline, static parallel execution and contract-aware adaptive execution.

## Constraints

Local-first, one operator, modest token budget, commodity hardware. Use public model APIs only when configured by operator. No distributed cluster or GPU dependency. Use mock provider to develop without continual paid calls.

## Non-goals for first release

Arbitrary programming languages, mobile app generation, production deployments, persistent cross-user learning, marketplace, autonomous external account access, enterprise permissions, fine-tuning or creating foundation models.

## Intended portfolio outputs

Working demo, documented source, architecture diagram, fixture suite, raw benchmark results, limitation report, concise project video and truthful resume bullets.

