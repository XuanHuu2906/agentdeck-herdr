# Installation Guide

## Prerequisites

- **OS:** Linux (tested on Fedora Workstation `x86_64`)
- **Python:** 3.10 or newer (standard library only)
- **Git:** 2.30 or newer
- **Herdr Desktop (`herdr-app`) & Herdr Core (`hc`):** Install from official Herdr releases before launching the desktop UI.
- **AI CLI Provider:** At least one of `agy` (Antigravity CLI) or `codex` (OpenAI Codex CLI), signed in with your own account.

## Install from Git Clone

```bash
git clone https://github.com/XuanHuu2906/agentdeck-herdr.git
cd agentdeck-herdr
./install.sh --check
./install.sh
```

### Installer Options

- `./install.sh --dry-run` — Preview target paths without writing files.
- `./install.sh --check` — Verify dependencies only.
- `./install.sh --yes` — Non-interactive installation.
- `./install.sh --prefix /custom/prefix` — Install the `agentdeck` launcher into `/custom/prefix/bin`.
- `./install.sh --no-switch-layout` — Skip layout check/activation.

## Installed Layout (XDG Compliant)

- Config: `${XDG_CONFIG_HOME:-~/.config}/agentdeck/config.json`
- Installed source, MCP & Project Memory: `${XDG_DATA_HOME:-~/.local/share}/agentdeck/`
- State, logs, queue, tasks & manifest: `${XDG_STATE_HOME:-~/.local/state}/agentdeck/`
- Cache: `${XDG_CACHE_HOME:-~/.cache}/agentdeck/`
- CLI wrapper: `~/.local/bin/agentdeck`
- Herdr UI assets: `${HERDR_APP_HOME:-~/.config/herdr-app}/{layouts,mods,themes,backgrounds}/`

After installation, you may safely delete the cloned repository directory; the installed copy is completely self-contained.
