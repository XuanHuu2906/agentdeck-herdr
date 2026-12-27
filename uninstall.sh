#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
KEEP_DATA=1
PURGE=0
ASSUME_YES=0

usage() {
  cat <<EOF
AgentDeck Uninstaller

Usage: ./uninstall.sh [OPTIONS]

Options:
  --help       Show this help message
  --dry-run    Show what would be removed without deleting anything
  --keep-data  Keep user config, project registry, and Project Memory (default)
  --purge      Also remove AgentDeck config, state, cache, and Project Memory (requires confirmation)
  --yes        Skip confirmation prompt (for automated tests only)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --keep-data) KEEP_DATA=1; PURGE=0; shift ;;
    --purge) PURGE=1; KEEP_DATA=0; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
XDG_STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"

CONFIG_DIR="${AGENTDECK_CONFIG_DIR:-$XDG_CONFIG_HOME/agentdeck}"
DATA_DIR="${AGENTDECK_DATA_DIR:-$XDG_DATA_HOME/agentdeck}"
STATE_DIR="${AGENTDECK_STATE_HOME:-$XDG_STATE_HOME/agentdeck}"
CACHE_DIR="${AGENTDECK_CACHE_DIR:-$XDG_CACHE_HOME/agentdeck}"
MANIFEST="${STATE_DIR}/manifest.json"

if [[ ! -f "$MANIFEST" ]]; then
  echo "No AgentDeck installation manifest found at ${MANIFEST}. Nothing to uninstall."
  exit 0
fi

safe_remove() {
  local target="$1"
  if [[ -z "$target" || "$target" == "/" || "$target" == "$HOME" ]]; then
    echo "Refusing unsafe delete target: ${target}" >&2
    exit 1
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[DRY-RUN] Would remove: ${target}"
    return 0
  fi
  if [[ -e "$target" || -L "$target" ]]; then
    rm -rf -- "$target"
    echo "[REMOVED] ${target}"
  fi
}

mapfile -t MANAGED < <(python3 -c '
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
for p in data.get("managed_paths", []):
    if isinstance(p, str) and p.strip():
        print(p)
' "$MANIFEST")

for p in "${MANAGED[@]}"; do
  safe_remove "$p"
done

if [[ "$PURGE" -eq 1 ]]; then
  if [[ "$DRY_RUN" -eq 0 && "$ASSUME_YES" -eq 0 ]]; then
    echo "WARNING: --purge will delete AgentDeck config, logs, and Project Memory (never deletes project source code)."
    read -r -p "Type PURGE to confirm: " confirm
    if [[ "$confirm" != "PURGE" ]]; then
      echo "Purge cancelled. Managed binaries/UI were removed; user data preserved."
      exit 0
    fi
  fi
  safe_remove "$CONFIG_DIR"
  safe_remove "$DATA_DIR"
  safe_remove "$STATE_DIR"
  safe_remove "$CACHE_DIR"
else
  if [[ "$DRY_RUN" -eq 0 ]]; then
    rm -f -- "$MANIFEST"
  else
    echo "[DRY-RUN] Would remove: ${MANIFEST}"
  fi
  echo "Preserved user config (${CONFIG_DIR}), Project Memory (${DATA_DIR}/projects), Herdr Desktop, herdr-core, and provider credentials."
fi

echo "AgentDeck uninstall complete."
