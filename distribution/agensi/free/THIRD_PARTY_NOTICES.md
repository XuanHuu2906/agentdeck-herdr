# Third-Party Notices and External Prerequisites

AgentDeck — Coding Orchestrator (Free) is licensed under the Apache License 2.0.

## Bundled Components

All files in this skill package (`SKILL.md`, `scripts/*.py`, `references/*.md`,
`templates/*.md`) are original or adapted from the Apache-2.0 AgentDeck
project. No third-party libraries, binaries, or dependency trees are bundled.

## Optional Runtime Prerequisites (Not Bundled)

This skill does not bundle or redistribute external runtimes. When running in
execution mode, it relies on standard tools provided by the host coding agent
environment under their own licenses:

- **Python 3.10+** — standard library only, used to execute the deterministic
  validation helper scripts (`scripts/*.py`). If Python or terminal execution
  is unavailable, the skill falls back to plan-only / policy-guided operation.
- **Git (optional)** — used strictly in read-only inspection mode (status,
  branch, HEAD, diff) when permitted by the host agent.
