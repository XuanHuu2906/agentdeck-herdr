# Development Guide

## Running All Checks Locally

```bash
make check
make test
```

## Updating From a New Source Archive

```bash
./update.sh
```

`update.sh` performs an atomic replacement of installed orchestrator, MCP, and UI files while preserving `${XDG_CONFIG_HOME:-~/.config}/agentdeck/config.json` and `${XDG_DATA_HOME:-~/.local/share}/agentdeck/projects/`.

## Building Release Archives

```bash
./scripts/build-release.sh
(cd dist && sha256sum -c SHA256SUMS)
```
