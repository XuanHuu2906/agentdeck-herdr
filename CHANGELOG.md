# Changelog

## [0.1.0-beta] - 2026-12-27

Initial public beta release of **AgentDeck** (`agentdeck-herdr`) for Linux
(primary tested distribution: Fedora Workstation).

### Added
- **AgentDeck Orchestrator (`agentdeck`):** XDG-portable Python standard-library
  CLI with 8 specialized agent roles, 4 execution profiles (`eco`, `balanced`,
  `performance`, `deep-review`), task dependency graph, controlled retry limit,
  automatic project discovery, persistent Project Memory, and resource-aware
  queueing.
- **Parent Report MCP (`herdr-parent-report-mcp`):** Single-tool local stdio
  MCP server with Linux `/proc` ancestry verification, dedup, rate limiting, and
  privacy-preserving audit logs.
- **Liquid Glass Workspace UI:** Herdr Desktop GPUI layout, mod, dark theme,
  31 original SVG line icons, and pre-blurred Aurora background supporting
  Agent Board, Task Board, Project Memory, Activity Timeline, Queue, Project
  Settings, Resource Monitor, and Dashboard/Focus/Split modes.
- **Safe Git Policy:** Opt-in Auto Local Commit (Manual Push) with pre-task
  baseline tracking, staged-change preservation, secret scanning, and
  Conventional Commits enforcement.
- **Managed Delegation & Persistent Leader Policy:** Automatic Leader bootstrap
  policy injection (`templates/leader-bootstrap.md`), session-only Leader CLI
  guard shims (`leader-guard/codex`, `leader-guard/agy`), per-project
  **Delegation Mode** (`auto`, `leader-only`, `delegate-first`, `review-only`)
  and **Implementation Provider** (`auto`, `codex`, `antigravity`) in CLI and
  Project Settings UI, post-spawn `herdr-core` Worker verification, and
  event-driven singleton Queue auto-sync (`queue watch` over `hc events` with
  `fcntl.flock` serialization to prevent duplicate dispatch).
- **Lifecycle Tooling:** `install.sh`, `uninstall.sh`, `update.sh`, `doctor.sh`,
  `scripts/build-release.sh`, and GitHub Actions CI workflows.
