# Contributing to AgentDeck

Thank you for your interest in contributing to AgentDeck.

## Development Setup

```bash
git clone https://github.com/XuanHuu2906/agentdeck-herdr.git
cd agentdeck-herdr
make check
make test
```

No API keys, provider accounts, or `sudo` privileges are required to run the
unit, integration, installer, and security test suites.

## Project Structure

- `orchestrator/` — Python standard-library orchestrator, role registry,
  project discovery, persistent project memory, task graph, and Git safety.
- `mcp/` — `herdr-parent-report-mcp` local stdio MCP server with Linux `/proc`
  parent-child identity verification.
- `desktop/` — Liquid Glass GPUI layout JSON, JavaScript mod, theme, SVG icons,
  and Aurora background asset for Herdr Desktop.
- `tests/` — Clean-environment unit, integration, installer, and security tests.
- `docs/` — User and developer documentation.

## Coding Conventions

- Python: standard library only; type annotations; no `shell=True` for dynamic
  commands; atomic writes for state files.
- Shell scripts: `set -euo pipefail`, POSIX/Bash-safe quoting, XDG-compliant
  paths, zero `sudo` inside user-level scripts.
- JavaScript (Herdr GPUI mod): no DOM/HTML/CSS APIs; use only documented
  `gpui-kit`, `gpui-base`, and `herdr` APIs.

## Adding an Agent Role or Provider

- Roles are defined in `orchestrator/orch_lib/roles.py`. Include explicit
  responsibilities, allowed scope, forbidden actions, and Definition of Done.
- New providers must respect user sandbox boundaries and never enable wildcard
  permissions or full-access flags by default.

## Pull Request Checklist

1. Run `make check` and `make test`.
2. Ensure no personal paths, credentials, or runtime data are staged.
3. Update relevant documentation in `docs/`.
