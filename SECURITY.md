# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.1.0-beta` | Active beta (Linux) |

## Security Model

AgentDeck follows a least-privilege architecture:

- **Parent-Child MCP Identity Verification:** `herdr-parent-report-mcp` exposes
  only a single tool (`report_to_parent`) with no `target` or `terminal_id`
  parameters. It verifies the calling process ancestry via Linux `/proc/<pid>/stat`
  (including `starttime` monotonicity) against `herdr-core` before delivering
  any report, wraps child output as untrusted data, and never stores raw report
  text in audit logs.
- **Safe Public Defaults:** `auto_commit`, `auto_push`, `auto_merge`,
  `auto_deploy`, and MCP automatic reporting are all **OFF** by default.
  AgentDeck never passes `--dangerously-skip-permissions`, `--yolo`, or
  wildcard MCP permissions.
- **Git Safeguards:** When Auto Local Commit is explicitly enabled for a
  project, only the Leader may commit, `git add .` / `-A` is blocked, pre-task
  user changes and staged files are preserved via `git commit --only`, secrets
  and `.env` files are rejected, and `git push` is never executed automatically.
- **Memory & Log Hygiene:** Secret patterns (API keys, bearer tokens, private
  keys) are redacted before writing Project Memory or logs.

## Known Limitations

- **Filesystem Read Isolation:** Codex's default Linux `workspace-write`
  sandbox blocks cross-project writes at the kernel level but may still allow
  reading files under `$HOME`. Antigravity relies on working-directory discipline
  and permission prompts unless run in a container or stricter sandbox.
- **Linux `/proc` Dependency:** MCP identity verification currently requires
  Linux `/proc` and is not supported on Windows or macOS.

## Reporting a Vulnerability

Please report security issues privately using GitHub Security Advisories on the
project repository (or open a minimal issue requesting a private channel).
**Never post API keys, tokens, credentials, or private repository contents in
public issues or pull requests.**
