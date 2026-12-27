#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
NEW_VERSION="$(tr -d '[:space:]' < "${SCRIPT_DIR}/VERSION")"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
XDG_STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
DATA_DIR="${AGENTDECK_DATA_DIR:-$XDG_DATA_HOME/agentdeck}"
STATE_DIR="${AGENTDECK_STATE_HOME:-$XDG_STATE_HOME/agentdeck}"

OLD_VERSION="not-installed"
if [[ -f "${DATA_DIR}/VERSION" ]]; then
  OLD_VERSION="$(tr -d '[:space:]' < "${DATA_DIR}/VERSION")"
fi

echo "=== AgentDeck Updater ==="
echo "Installed version : ${OLD_VERSION}"
echo "Source version    : ${NEW_VERSION}"
echo "Preserving user configuration and Project Memory..."

# Delegate to atomic, idempotent installer with rollback support
exec "${SCRIPT_DIR}/install.sh" --yes --no-switch-layout "$@"
