# Security Guide

See the top-level [SECURITY.md](../SECURITY.md) for the full security policy.

Key operational safeguards:
- **Zero global CLI modification:** AgentDeck passes scoped MCP flags per Worker session instead of modifying `~/.codex/config.toml` or global Antigravity settings.
- **No dangerous bypass flags:** Never invokes `--dangerously-skip-permissions`, `--yolo`, or `hc send --force`.
- **Safe opt-in Auto Local Commit:** Uses `git commit --only -- <explicit_files>` so pre-existing user staged changes are preserved; rejects `.env` files, secret patterns, failing tests, and read-only task types.
