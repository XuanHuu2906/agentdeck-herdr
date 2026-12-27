#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if command -v agentdeck >/dev/null 2>&1; then
  exec agentdeck doctor "$@"
fi
exec python3 "${SCRIPT_DIR}/orchestrator/launchers/agentdeck-orch" doctor "$@"
