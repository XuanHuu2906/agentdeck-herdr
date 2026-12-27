#!/usr/bin/env bash
# Synthetic demo workflow script for AgentDeck (safe, local-only, no API calls)
set -euo pipefail

DEMO_DIR="${1:-/tmp/agentdeck-demo-atlas-api}"
mkdir -p "$DEMO_DIR"
if [[ ! -d "$DEMO_DIR/.git" ]]; then
  git -C "$DEMO_DIR" init -b main
  git -C "$DEMO_DIR" config user.name "Example User"
  git -C "$DEMO_DIR" config user.email "example@localhost"
  printf '# Atlas API\n' > "$DEMO_DIR/README.md"
  printf '[project]\nname = "atlas-api"\n' > "$DEMO_DIR/pyproject.toml"
  git -C "$DEMO_DIR" add README.md pyproject.toml
  git -C "$DEMO_DIR" commit -m "chore: initial demo project"
fi

agentdeck project register "$DEMO_DIR" --name atlas-api --profile balanced
agentdeck memory show atlas-api
agentdeck role list
