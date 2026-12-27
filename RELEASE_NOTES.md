# AgentDeck v0.1.0-beta Release Notes

First public beta of **AgentDeck**, an independent community multi-agent
development workspace for Herdr on Linux.

## Highlights

- **Zero-dependency Python Orchestrator** (`agentdeck`) with full XDG directory
  isolation (`~/.config/agentdeck`, `~/.local/share/agentdeck`,
  `~/.local/state/agentdeck`).
- **8 Reusable Agent Roles** (Leader, Architect, Backend, Frontend, ML, Code
  Reviewer, Tester, DevOps) with per-project provider overrides.
- **Persistent Project Memory** with atomic writes, corruption recovery,
  secret redaction, and Git staleness detection.
- **Scoped Parent-Report MCP** verified via Linux `/proc` process ancestry.
- **Liquid Glass Desktop UI** for Herdr Desktop with Agent Board, Task Board,
  Memory Panel, Timeline, Queue, Settings, and full process-tree RAM/PSS/CPU
  monitoring.
- **Safe Public Defaults:** `balanced` profile, `auto_commit=false`,
  `auto_push=false`, opt-in MCP auto-reporting, zero telemetry.

## Tested Platform

- **Primary tested distribution:** Fedora Workstation (Linux x86_64, Python 3.10+,
  Herdr Desktop `0.1.21`, `herdr-core 0.1.23`).
- Other Linux distributions should work where Python 3.10+, Git, and Herdr are
  available, but have not yet been formally tested. Windows and macOS are not
  currently supported due to Linux `/proc` MCP identity verification.

## Verification & Known Limitations

- See `docs/TEST_REPORT.md` for the full 70-scenario test matrix and `SHA256SUMS`
  for archive integrity verification.
- Both `.tar.gz` and `.zip` release archives are built with neutral ownership
  and stripped Unix UID/GID extra fields (`tar --owner=0 --group=0`, `zip -X`).
- Independent `gitleaks` scanning and GitHub-hosted Actions runners have not yet
  been executed in this local pre-publication build; both will run once pushed
  to GitHub or when `gitleaks` is installed locally.
- Clean demo screenshots are marked `NOT_AVAILABLE` in `0.1.0-beta` to ensure
  zero private workstation leakage.
