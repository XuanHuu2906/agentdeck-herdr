<p align="center">
  <img src="docs/images/agentdeck-banner.svg" alt="AgentDeck Banner" width="820"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.1.0--beta-2563eb" alt="Version 0.1.0-beta"/>
  <img src="https://img.shields.io/badge/license-Apache--2.0-34d399" alt="License Apache-2.0"/>
  <img src="https://img.shields.io/badge/platform-Linux%20(Fedora%20tested)-60a5fa" alt="Platform Linux"/>
  <img src="https://img.shields.io/badge/python-3.10%2B%20stdlib--only-a78bfa" alt="Python 3.10+"/>
</p>

# AgentDeck

**An autonomous multi-agent development workspace for Herdr, featuring intelligent task orchestration, persistent project memory, resource-aware agent management, and a Liquid Glass desktop interface.**

> **Notice:** AgentDeck is an independent community open-source project built for Herdr. It is not affiliated with, endorsed by, or developed by Herdr, OpenAI, Google, Anthropic, or Apple.

---

## What Is AgentDeck?

AgentDeck turns [Herdr Desktop](https://herdr.dev) and `herdr-core` into a structured, resource-aware multi-agent workspace on Linux. Instead of manually juggling terminal tabs, copy-pasting MCP flags, or losing context between sessions, AgentDeck provides a centralized orchestrator (`agentdeck`), a least-privilege parent-report MCP server, persistent per-project memory, and a translucent Liquid Glass GPUI workspace.

## Why AgentDeck?

- **Zero-dependency Python core:** Uses only the Python 3.10+ standard library and XDG directories.
- **Least-privilege multi-agent reporting:** Workers report only to their verified parent Leader via a single-tool MCP server validated against Linux `/proc` process ancestry.
- **Resource-aware by default:** Built for everyday 16 GB laptops — monitors real full-process-tree RSS/PSS/CPU and Linux memory pressure (PSI) before spawning new agents.
- **Safe public defaults:** No `--yolo`, no `--dangerously-skip-permissions`, no wildcard MCP approval, no automatic `git push`, and zero telemetry.

## Features

- **Liquid Glass Workspace UI:** Floating navigation, frosted panels, 31 original SVG line icons, pre-blurred Aurora background, and Dashboard / Focus / Split workspace modes.
- **Multi-Project Management:** Register projects with automatic metadata-only technology discovery (Java/Spring, Node/React/Vite, Python/FastAPI/ML, Docker, databases), pinning, and per-project settings.
- **8 Specialized Agent Roles:** Leader, Architect, Backend Developer, Frontend Developer, ML Engineer, Code Reviewer (read-only), Tester, and DevOps Engineer.
- **Persistent Project Memory:** Stored outside project repositories (never dirties `git status`), with atomic writes, corruption recovery, secret redaction, and Git staleness detection.
- **Task Graph & Controlled Self-Correction:** Dependency cycle detection, file-overlap guards, Definition-of-Done verification, and capped retries (`max_retry_rounds = 2`).
- **Four Execution Profiles:** `eco`, `balanced` (default), `performance`, and `deep-review`.
- **Per-Project Delegation Modes & Managed Delegation Guardrails:** `auto` (public default), `leader-only`, `delegate-first`, and `review-only` (independent of Execution Profile), paired with automatic Leader bootstrap policy injection, post-spawn `herdr-core` verification, and a session-only Leader CLI guard that blocks direct `codex` / `agy` shell bypasses without modifying global configs or repository `AGENTS.md`.
- **Opt-In Auto Local Commit (Manual Push):** Pre-task Git baseline tracking, `git commit --only` to preserve user staged changes, secret scanning, and Conventional Commits validation.
- **Agent Board, Task Board, Queue & Activity Timeline:** Clear separation between live agent sessions and tracked work items.

## Architecture

```mermaid
flowchart LR
  User["Developer (Herdr Desktop · Liquid Glass UI)"] --> CLI["agentdeck CLI (Orchestrator)"]
  CLI --> Mem["Persistent Project Memory & Task Graph"]
  CLI --> Core["herdr-core (hc)"]
  Core --> Leader["Leader Agent (e.g., Antigravity)"]
  Leader --> CLI
  Core --> Worker["Worker Agent (e.g., Codex / Antigravity)"]
  Worker --> MCP["herdr-parent-report-mcp (Linux /proc verified)"]
  MCP --> Core
  Core --> Leader
```

## How It Works

1. Register a project folder via the UI (`+ Add Project`) or `agentdeck project register <path>`.
2. Start or reuse the project's Leader and submit a task via **New Task** (or `agentdeck task create --dispatch`).
3. The Leader evaluates complexity under your chosen Execution Profile, optionally delegates scoped work to a Worker, receives structured MCP reports, verifies `git diff` and targeted tests, updates Project Memory, and releases the temporary Worker.

## Quick Start

```bash
git clone https://github.com/XuanHuu2906/agentdeck-herdr.git
cd agentdeck-herdr
./install.sh
agentdeck doctor
```

Activate the Liquid Glass layout in Herdr Desktop:

```bash
herdr-app do layout.switch '{"name":"agentdeck-liquid-glass"}'
```

> **Screenshots:** Clean demo screenshots are marked `NOT_AVAILABLE` in `0.1.0-beta` to guarantee zero leakage of private workstation sessions; see [`docs/images/`](docs/images/) for the original AgentDeck SVG logo and banner.

## System Requirements

| Requirement | Minimum / Tested | Notes |
| :--- | :--- | :--- |
| Operating System | Linux (`x86_64`) | Primary tested distribution: **Fedora Workstation** |
| Python | 3.10+ | Standard library only |
| Git | 2.30+ | Required for discovery, diffs, worktrees, safe local commit |
| Herdr Desktop & Core | `herdr-app 0.1.21`, `hc 0.1.23` | Installed separately (not bundled) |
| RAM | 16 GB recommended | Enforces `min_available_ram_mb = 2048` guard |

## Supported Providers

Users bring their own AI CLI accounts. AgentDeck never stores API keys or credentials.

| Provider | CLI | Status in `0.1.0-beta` |
| :--- | :--- | :--- |
| Antigravity CLI | `agy` | Tested (Leader & Worker with `--no-server`) |
| OpenAI Codex CLI | `codex` | Tested (Worker & Reviewer with `--no-daemon`) |
| Claude Code CLI | `claude` | Optional / unverified in `0.1.0-beta` (blocked until authenticated) |

You can use **only Antigravity**, **only Codex**, or **both together** (e.g., Antigravity Leader + Codex Backend/Reviewer Workers).

## Execution Profiles & Delegation Modes

| Profile | Max Workers / Project | Purpose |
| :--- | :---: | :--- |
| `eco` | 0 | Leader handles everything directly; lowest token/RAM cost |
| `balanced` (default) | 1 | Leader delegates at most 1 Worker when genuinely useful |
| `performance` | 2 | Up to 2 independent parallel Workers |
| `deep-review` | 2 (3 with explicit override) | Intensive multi-agent review within global caps |

Each project also stores an independent **Delegation Mode** (still bounded by Execution Profile and resource limits):

| Delegation Mode | Behavior |
| :--- | :--- |
| `auto` (public default) | Leader decides whether to execute directly or spawn managed Workers |
| `leader-only` | Leader handles all work directly; orchestrator rejects Worker spawns (exit 3) unless explicitly overridden |
| `delegate-first` | Leader plans, delegates implementation to managed Workers (using `implementation_provider`), then reviews and tests |
| `review-only` | Leader coordinates, reviews, and tests only; all source code changes go to managed Workers |

### Prompt Guidance vs Technical Enforcement

- **Technically enforced:** Execution Profile slot caps (`eco` rejects Workers, `balanced` caps at 1, `performance` caps at 2, excess tasks queue), event-driven automatic Queue sync (`queue watch` subscribing to `hc events`, serialized by `fcntl.flock` to prevent duplicate dispatch, self-terminating when empty), `leader-only` rejection in `worker start`, post-spawn `hc get` verification, `task create --scope` file-overlap check against `running` tasks, Linux `/proc` MCP parent routing, and a session-only `PATH` guard shim inside Leader sessions that blocks direct `codex`/`agy` shell invocations (exit 126) without touching global configs or user repositories.
- **Prompt-guided:** Natural-language delegation recognition, `delegate-first` / `review-only` workflow discipline (preventing the Leader from using its own file-edit tools in `review-only` mode), runtime filesystem isolation between parallel Workers in the same worktree (separate `git worktree` per Worker is required for OS-level file isolation), and avoiding direct absolute-path CLI bypasses (an explicit absolute path such as `/path/to/codex` can bypass a `PATH` shim).

## Agent Roles

1. `leader` · 2. `architect` · 3. `backend-developer` · 4. `frontend-developer` · 5. `ml-engineer` · 6. `code-reviewer` (read-only) · 7. `tester` · 8. `devops-engineer`. See [docs/roles.md](docs/roles.md).

## Project Memory & Multi-Agent Workflow

Project Memory is stored under `${XDG_DATA_HOME:-~/.local/share}/agentdeck/projects/<project-id>/` so project repositories stay clean. Start a new session and run `agentdeck project continue <project>` (or click **Continue Last Session**) to resume work without replaying full transcripts. See [docs/project-memory.md](docs/project-memory.md) and [docs/workflows.md](docs/workflows.md).

## Resource Management & Configuration

Default public limits: `max_active_agents = 4`, `max_active_projects = 2`, `max_workers_per_project = 1`, `max_retry_rounds = 2`, `min_available_ram_mb = 2048`. Auto Local Commit and MCP automatic reporting are **OFF** by default and can be enabled per project. See [docs/configuration.md](docs/configuration.md).

## Security Model

- Single-tool MCP (`report_to_parent`) verified via Linux `/proc/<pid>/stat` ancestry and `starttime` monotonicity.
- No `--yolo`, no `--dangerously-skip-permissions`, no wildcard MCP permissions, no automatic `git push`.
- Automatic secret redaction in memory/logs and secret scanning before optional local commits.

See [SECURITY.md](SECURITY.md) and [docs/security.md](docs/security.md).

## Usage Examples

```bash
# Register a project and inspect detected stack
agentdeck project register ~/projects/atlas-api --profile balanced --delegation-mode auto

# Change per-project Delegation Mode & default implementation provider
agentdeck project set-delegation atlas-api delegate-first --implementation-provider codex

# Start or reuse Leader and dispatch a task
agentdeck task create --dispatch --project atlas-api \
  --title "Add health endpoint" \
  --description "Add GET /health endpoint with unit test."

# Resume previous session with a fresh Leader
agentdeck project continue atlas-api

# Check live agents, process-tree RAM/PSS/CPU, and queue
agentdeck status
```

## Compatibility Matrix

| Platform | Status | Notes |
| :--- | :--- | :--- |
| Fedora Workstation (Linux x86_64) | **Tested** | Full install, uninstall, MCP, and Liquid Glass UI verified |
| Other Linux distributions (Ubuntu, Arch, etc.) | **Community / Untested** | Expected to work with Python 3.10+, Git, and Herdr |
| macOS / Windows | **Not Supported** | MCP identity verification depends on Linux `/proc` |

## Documentation

- [Installation](docs/installation.md) · [Quick Start](docs/quickstart.md) · [Architecture](docs/architecture.md)
- [Configuration](docs/configuration.md) · [Providers](docs/providers.md) · [Roles](docs/roles.md)
- [Project Memory](docs/project-memory.md) · [Workflows](docs/workflows.md) · [Security](docs/security.md)
- [Troubleshooting](docs/troubleshooting.md) · [Mobile Remote Guide](docs/mobile.md) · [Development](docs/development.md) · [Uninstall](docs/uninstall.md)
- [Test Report (70 Scenarios)](docs/TEST_REPORT.md) · [Tiếng Việt (README.vi.md)](README.vi.md)

## Roadmap

- Containerized clean-distro CI verification (Fedora & Ubuntu).
- Cross-platform process ancestry verification for macOS.
- Additional provider adapters contributed by the community.

## Contributing & License

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

Licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Acknowledgements

Built for the [Herdr](https://herdr.dev) terminal workspace ecosystem.
