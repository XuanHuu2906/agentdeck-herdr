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
- **Safe Public Defaults:** `balanced` profile, `auto` delegation mode, `auto_commit=false`,
  `auto_push=false`, opt-in MCP auto-reporting, zero telemetry.
- **Managed Delegation Enforcement & Persistent Leader Policy:**
  - Every Leader started via `agentdeck leader start` automatically receives the
    persistent Leader bootstrap policy (`templates/leader-bootstrap.md`) and
    session-only environment without overwriting repository `AGENTS.md` or
    global CLI configs.
  - Per-project **Delegation Mode** (`auto`, `leader-only`, `delegate-first`,
    `review-only`) and **Implementation Provider** (`auto`, `codex`,
    `antigravity`) persisted independently of Execution Profile, configurable
    via CLI (`agentdeck project set-delegation`) and the Project Settings dialog.
  - **Technical Guardrails vs Prompt Guidance:** Execution Profile caps (`eco`,
    `balanced`, `performance`), event-driven Queue auto-sync (`queue watch`
    over `hc events` with `fcntl.flock` duplicate-dispatch prevention, exiting
    when empty), `leader-only` rejection (exit 3), `task create --scope`
    overlap check against running tasks, post-spawn `hc get` verification
    (`verified: true`), Linux `/proc` MCP parent verification, and the
    session-only `leader-guard` `PATH` shim (blocking direct `codex` / `agy`
    shell calls with exit 126) are technically enforced. Natural-language
    delegation recognition, `delegate-first` / `review-only` workflow
    discipline (preventing Leader self-edits in `review-only`), OS-level file
    isolation between parallel Workers in the same worktree, and avoiding
    explicit absolute-path CLI bypasses remain prompt-guided.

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
