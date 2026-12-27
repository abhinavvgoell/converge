# Converge development instructions

Read README.md, docs/PROJECT_CHARTER.md, docs/ARCHITECTURE.md and the current milestone in docs/ROADMAP.md before changing code.

- Implement the next incomplete backlog item with its acceptance criterion. Update only completed items and record evidence.
- Ship the smallest vertical slice first. Support one target stack and one real provider before expanding.
- Preserve contracts, output schema and run-state semantics. Changes to these require a decision entry in docs/DECISIONS.md.
- Use typed Pydantic models and clear Python modules. Keep dependencies minimal. Prefer existing components.
- Agent-produced code and commands are untrusted. Run commands in the configured sandbox with bounded time, output and file access. Git worktrees provide change isolation, while the container provides process isolation. Never expose API keys to generated projects.
- Use mock provider fixtures for deterministic testing, then opt-in live model smoke runs. Never invent quality, cost or latency results.
- Record important decisions, known limitations, and verification commands. Complete milestone tests before expanding scope.
- Use docs/REUSE.md before importing third-party source code. Track license, author, upstream commit, file paths and modifications.
- Do not introduce optional features into MVP without replacing an equivalent amount of work or updating the plan after explicit scope discussion.
- Keep generated projects and execution data in ignored directories. Do not publish automatically.

