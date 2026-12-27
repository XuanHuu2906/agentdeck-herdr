# Persistent Project Memory

Each registered project receives a stable hash directory under `${XDG_DATA_HOME:-~/.local/share}/agentdeck/projects/<project-id>/` containing:

- `project.json` — Per-project configuration and Git policy overrides.
- `context.md`, `architecture.md`, `progress.md`, `decisions.md`, `last-session.md`.
- `pending-tasks.json`, `test-results.json`, `memory-index.json`.

## Guarantees

- Stored outside project repositories so `git status` stays clean.
- Atomic locked writes (`fcntl.flock`) with automatic `.corrupt-<ts>` quarantine if JSON is damaged.
- Automatic secret redaction before writing.
- Git staleness detection compares recorded `HEAD`/branch/dirty files against live Git state.

## Commands

```bash
agentdeck memory status atlas-api
agentdeck memory show atlas-api
agentdeck memory refresh atlas-api
agentdeck memory compact atlas-api
agentdeck memory export atlas-api
agentdeck memory reset atlas-api --confirm
```
