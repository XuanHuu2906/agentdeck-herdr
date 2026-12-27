# Uninstall Guide

## Standard Uninstall (Preserves Config & Project Memory)

```bash
./uninstall.sh --dry-run
./uninstall.sh
```

Removes only files listed in `${XDG_STATE_HOME:-~/.local/state}/agentdeck/manifest.json` (the `agentdeck` CLI wrapper, installed orchestrator/MCP source, and AgentDeck Liquid Glass layout/mod/theme/background). Preserves Herdr Desktop, `herdr-core`, provider CLIs, user configuration, Project Memory, and all project source code.

## Full Purge (Removes AgentDeck Config & Project Memory)

```bash
./uninstall.sh --purge
```

Prompts you to type `PURGE` before deleting `${XDG_CONFIG_HOME:-~/.config}/agentdeck`, `${XDG_DATA_HOME:-~/.local/share}/agentdeck`, `${XDG_STATE_HOME:-~/.local/state}/agentdeck`, and `${XDG_CACHE_HOME:-~/.cache}/agentdeck`. Project source code directories are **never** deleted.
