#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(tr -d '[:space:]' < "${SCRIPT_DIR}/VERSION")"

DRY_RUN=0
CHECK_ONLY=0
ASSUME_YES=0
NO_SWITCH_LAYOUT=0
PREFIX=""

usage() {
  cat <<EOF
AgentDeck Installer (v${VERSION})

Usage: ./install.sh [OPTIONS]

Options:
  --help               Show this help message and exit
  --dry-run            Show planned changes without modifying any files
  --check              Check prerequisites and exit
  --yes                Non-interactive install (accept defaults)
  --prefix <dir>       Install launcher under <dir>/bin (default: ~/.local)
  --no-switch-layout   Do not switch active Herdr Desktop layout
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) usage; exit 0 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --check) CHECK_ONLY=1; shift ;;
    --yes|-y) ASSUME_YES=1; shift ;;
    --no-switch-layout) NO_SWITCH_LAYOUT=1; shift ;;
    --prefix)
      [[ $# -ge 2 ]] || { echo "Error: --prefix requires a directory argument" >&2; exit 2; }
      PREFIX="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

# Respect XDG Base Directory Specification
XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
XDG_STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"

CONFIG_DIR="${AGENTDECK_CONFIG_DIR:-$XDG_CONFIG_HOME/agentdeck}"
DATA_DIR="${AGENTDECK_DATA_DIR:-$XDG_DATA_HOME/agentdeck}"
STATE_DIR="${AGENTDECK_STATE_HOME:-$XDG_STATE_HOME/agentdeck}"
CACHE_DIR="${AGENTDECK_CACHE_DIR:-$XDG_CACHE_HOME/agentdeck}"
HERDR_APP_DIR="${HERDR_APP_HOME:-$XDG_CONFIG_HOME/herdr-app}"

if [[ -n "$PREFIX" ]]; then
  BIN_DIR="${PREFIX%/}/bin"
else
  BIN_DIR="${AGENTDECK_BIN_DIR:-$HOME/.local/bin}"
fi

# Safety check: reject symlinks for root install directories
reject_symlink() {
  local p="$1"
  if [[ -L "$p" ]]; then
    echo "Security error: refusing to write through symlink: $p" >&2
    exit 1
  fi
}

echo "=== AgentDeck v${VERSION} — Preflight Check ==="
OS_NAME="$(uname -s)"
ARCH_NAME="$(uname -m)"
echo "[INFO] Platform: ${OS_NAME} (${ARCH_NAME})"
if [[ "$OS_NAME" != "Linux" ]]; then
  echo "[WARN] AgentDeck MCP identity verification currently targets Linux (/proc)."
fi

MISSING_REQUIRED=0

if command -v python3 >/dev/null 2>&1; then
  PY_BIN="$(command -v python3)"
  if "$PY_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    PY_VER="$("$PY_BIN" -c 'import platform; print(platform.python_version())')"
    echo "[PASS] Python ${PY_VER}"
  else
    echo "[FAIL] Python >= 3.10 is required"
    MISSING_REQUIRED=1
  fi
else
  echo "[FAIL] python3 not found in PATH"
  MISSING_REQUIRED=1
fi

if command -v git >/dev/null 2>&1; then
  echo "[PASS] Git $(git --version | awk '{print $3}')"
else
  echo "[FAIL] git not found in PATH"
  MISSING_REQUIRED=1
fi

if command -v herdr-app >/dev/null 2>&1 || [[ -x "$HOME/.local/bin/herdr-app" ]]; then
  echo "[PASS] Herdr Desktop (herdr-app)"
else
  echo "[WARN] Herdr Desktop (herdr-app) not found. Install Herdr Desktop before launching the Liquid Glass UI."
fi

if command -v hc >/dev/null 2>&1 || [[ -x "$HOME/.local/bin/hc" ]]; then
  echo "[PASS] Herdr Core (hc)"
else
  echo "[WARN] Herdr Core (hc) not found. Agent orchestration requires herdr-core."
fi

PROVIDERS=()
for cli in agy codex claude; do
  if command -v "$cli" >/dev/null 2>&1; then
    PROVIDERS+=("$cli")
  fi
done
if [[ ${#PROVIDERS[@]} -gt 0 ]]; then
  echo "[PASS] AI CLI providers detected: ${PROVIDERS[*]}"
else
  echo "[WARN] No AI CLI providers detected in PATH (agy, codex, claude). Install and sign in to your preferred provider."
fi

if [[ "$MISSING_REQUIRED" -ne 0 ]]; then
  echo "Install aborted: missing required dependencies (Python >= 3.10 and Git)." >&2
  exit 1
fi

if [[ "$CHECK_ONLY" -eq 1 ]]; then
  echo "Preflight check passed."
  exit 0
fi

echo ""
echo "Planned installation paths:"
echo "  Config : ${CONFIG_DIR}"
echo "  Data   : ${DATA_DIR}"
echo "  State  : ${STATE_DIR}"
echo "  Cache  : ${CACHE_DIR}"
echo "  CLI    : ${BIN_DIR}/agentdeck"
echo "  Herdr  : ${HERDR_APP_DIR} (layout, mod, theme, background)"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY-RUN] No files were modified."
  exit 0
fi

if [[ "$ASSUME_YES" -eq 0 && -t 0 ]]; then
  read -r -p "Proceed with installation? [Y/n] " ans
  if [[ -n "$ans" && ! "$ans" =~ ^[Yy]$ ]]; then
    echo "Installation cancelled."
    exit 0
  fi
fi

for d in "$CONFIG_DIR" "$DATA_DIR" "$STATE_DIR" "$CACHE_DIR" "$BIN_DIR" "$HERDR_APP_DIR"; do
  reject_symlink "$d"
done

BACKUP_DIR="${STATE_DIR}/backups/install-$(date +%Y%m%d-%H%M%S)"
STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/agentdeck-install.XXXXXX")"
INSTALLED_SUCCESS=0

rollback() {
  rm -rf "$STAGE_DIR"
  if [[ "$INSTALLED_SUCCESS" -eq 0 && -d "$BACKUP_DIR" ]]; then
    echo "Installation failed; restoring backed-up files from ${BACKUP_DIR}..." >&2
    if [[ -f "${BACKUP_DIR}/agentdeck.bin" ]]; then
      cp -a "${BACKUP_DIR}/agentdeck.bin" "${BIN_DIR}/agentdeck" || true
    fi
    if [[ -f "${BACKUP_DIR}/agentdeck-liquid-glass.json" ]]; then
      cp -a "${BACKUP_DIR}/agentdeck-liquid-glass.json" "${HERDR_APP_DIR}/layouts/agentdeck-liquid-glass.json" || true
    fi
  fi
}
trap rollback EXIT

mkdir -p "$CONFIG_DIR" "$DATA_DIR" "$STATE_DIR/logs" "$STATE_DIR/backups" "$CACHE_DIR" "$BIN_DIR"
mkdir -p "$HERDR_APP_DIR/layouts" "$HERDR_APP_DIR/mods" "$HERDR_APP_DIR/themes" "$HERDR_APP_DIR/backgrounds"
mkdir -p "$BACKUP_DIR"

# Backup any existing AgentDeck-owned files before overwriting
[[ -f "${BIN_DIR}/agentdeck" ]] && cp -a "${BIN_DIR}/agentdeck" "${BACKUP_DIR}/agentdeck.bin"
[[ -f "${HERDR_APP_DIR}/layouts/agentdeck-liquid-glass.json" ]] && cp -a "${HERDR_APP_DIR}/layouts/agentdeck-liquid-glass.json" "${BACKUP_DIR}/agentdeck-liquid-glass.json"

# Stage orchestrator + MCP cleanly (excluding __pycache__)
cp -a "${SCRIPT_DIR}/orchestrator" "${STAGE_DIR}/orchestrator"
cp -a "${SCRIPT_DIR}/mcp" "${STAGE_DIR}/mcp"
find "${STAGE_DIR}" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

# Atomic swap into DATA_DIR
rm -rf "${DATA_DIR}/orchestrator.new" "${DATA_DIR}/mcp.new"
mv "${STAGE_DIR}/orchestrator" "${DATA_DIR}/orchestrator.new"
mv "${STAGE_DIR}/mcp" "${DATA_DIR}/mcp.new"
rm -rf "${DATA_DIR}/orchestrator" "${DATA_DIR}/mcp"
mv "${DATA_DIR}/orchestrator.new" "${DATA_DIR}/orchestrator"
mv "${DATA_DIR}/mcp.new" "${DATA_DIR}/mcp"
printf "%s\n" "$VERSION" > "${DATA_DIR}/VERSION"
chmod +x "${DATA_DIR}/orchestrator/launchers/agentdeck-orch"
if [[ -d "${DATA_DIR}/orchestrator/launchers/leader-guard" ]]; then
  chmod +x "${DATA_DIR}/orchestrator/launchers/leader-guard/"*
fi

# Initialize default config ONLY if user does not already have one (idempotent!)
if [[ ! -f "${CONFIG_DIR}/config.json" ]]; then
  cp "${DATA_DIR}/orchestrator/defaults/config.json" "${CONFIG_DIR}/config.json"
  chmod 600 "${CONFIG_DIR}/config.json"
fi

# Install AgentDeck Liquid Glass UI assets into Herdr Desktop home (never touches other layouts/mods)
cp "${SCRIPT_DIR}/desktop/layouts/agentdeck-liquid-glass.json" "${HERDR_APP_DIR}/layouts/agentdeck-liquid-glass.json"
rm -rf "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass.new"
cp -a "${SCRIPT_DIR}/desktop/mods/agentdeck-liquid-glass" "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass.new"
rm -rf "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass"
mv "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass.new" "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass"
cp "${SCRIPT_DIR}/desktop/themes/agentdeck-liquid-glass.json" "${HERDR_APP_DIR}/themes/agentdeck-liquid-glass.json"
cp "${SCRIPT_DIR}/desktop/assets/agentdeck-aurora.png" "${HERDR_APP_DIR}/backgrounds/agentdeck-aurora.png"

# Install standalone CLI wrapper (works even after deleting the git clone directory)
cat > "${BIN_DIR}/agentdeck.tmp" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export AGENTDECK_CONFIG_DIR="\${AGENTDECK_CONFIG_DIR:-${CONFIG_DIR}}"
export AGENTDECK_DATA_DIR="\${AGENTDECK_DATA_DIR:-${DATA_DIR}}"
export AGENTDECK_STATE_DIR="\${AGENTDECK_STATE_DIR:-${STATE_DIR}}"
export AGENTDECK_CACHE_DIR="\${AGENTDECK_CACHE_DIR:-${CACHE_DIR}}"
export AGENTDECK_MCP_DIR="\${AGENTDECK_MCP_DIR:-${DATA_DIR}/mcp}"
exec python3 "${DATA_DIR}/orchestrator/launchers/agentdeck-orch" "\$@"
EOF
chmod 755 "${BIN_DIR}/agentdeck.tmp"
mv "${BIN_DIR}/agentdeck.tmp" "${BIN_DIR}/agentdeck"

# Write installation manifest for safe uninstallation
"$PY_BIN" - <<PYEOF
import json, time
manifest = {
    "version": "${VERSION}",
    "installed_ms": int(time.time() * 1000),
    "config_dir": "${CONFIG_DIR}",
    "data_dir": "${DATA_DIR}",
    "state_dir": "${STATE_DIR}",
    "cache_dir": "${CACHE_DIR}",
    "bin_path": "${BIN_DIR}/agentdeck",
    "managed_paths": [
        "${BIN_DIR}/agentdeck",
        "${DATA_DIR}/orchestrator",
        "${DATA_DIR}/mcp",
        "${DATA_DIR}/VERSION",
        "${HERDR_APP_DIR}/layouts/agentdeck-liquid-glass.json",
        "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass",
        "${HERDR_APP_DIR}/themes/agentdeck-liquid-glass.json",
        "${HERDR_APP_DIR}/backgrounds/agentdeck-aurora.png",
    ],
}
with open("${STATE_DIR}/manifest.json", "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=2)
    fh.write("\n")
PYEOF

# Smoke tests
"${BIN_DIR}/agentdeck" --version
"${BIN_DIR}/agentdeck" doctor || true

if [[ "$NO_SWITCH_LAYOUT" -eq 0 ]] && command -v herdr-app >/dev/null 2>&1; then
  herdr-app check "${HERDR_APP_DIR}/mods/agentdeck-liquid-glass" >/dev/null 2>&1 || true
fi

INSTALLED_SUCCESS=1
echo ""
echo "=== AgentDeck v${VERSION} installed successfully ==="
echo "Run 'agentdeck doctor' to verify your environment."
echo "To activate the Liquid Glass layout in Herdr Desktop:"
echo "  herdr-app do layout.switch '{\"name\":\"agentdeck-liquid-glass\"}'"
if [[ ":$PATH:" != *":${BIN_DIR}:"* ]]; then
  echo "Note: add '${BIN_DIR}' to your PATH if 'agentdeck' is not found in new shells."
fi
