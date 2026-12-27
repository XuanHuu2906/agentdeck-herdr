#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
VERSION="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
PKG_NAME="agentdeck-${VERSION}"
DIST_DIR="${REPO_ROOT}/dist"

mkdir -p "$DIST_DIR"
rm -f "${DIST_DIR}/${PKG_NAME}.tar.gz" "${DIST_DIR}/${PKG_NAME}.zip" "${DIST_DIR}/SHA256SUMS"

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/agentdeck-release.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT

TARGET="${STAGE}/${PKG_NAME}"
mkdir -p "$TARGET"

ALLOWLIST=(
  README.md
  README.vi.md
  LICENSE
  NOTICE
  THIRD_PARTY_NOTICES.md
  CHANGELOG.md
  CONTRIBUTING.md
  SECURITY.md
  CODE_OF_CONDUCT.md
  RELEASE_NOTES.md
  VERSION
  .gitignore
  .gitattributes
  .editorconfig
  Makefile
  install.sh
  uninstall.sh
  update.sh
  doctor.sh
  orchestrator
  mcp
  desktop
  config
  scripts
  tests
  examples
  docs
  .github
)

for item in "${ALLOWLIST[@]}"; do
  if [[ -e "${REPO_ROOT}/${item}" ]]; then
    cp -a "${REPO_ROOT}/${item}" "${TARGET}/${item}"
  fi
done

# Strip any cache/bytecode or stray symlinks pointing outside TARGET
find "$TARGET" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find "$TARGET" -name "*.pyc" -delete 2>/dev/null || true
find "$TARGET" -name ".git" -exec rm -rf {} + 2>/dev/null || true

# Verify no external symlinks exist inside release tree
python3 - "$TARGET" <<'PYEOF'
import os, sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
for dirpath, dirnames, filenames in os.walk(root):
    for name in dirnames + filenames:
        p = Path(dirpath) / name
        if p.is_symlink():
            target = p.resolve()
            try:
                target.relative_to(root)
            except ValueError:
                print(f"ERROR: External symlink detected in release stage: {p} -> {target}", file=sys.stderr)
                sys.exit(1)
PYEOF

# Ensure executable permissions
chmod 755 "${TARGET}/install.sh" "${TARGET}/uninstall.sh" "${TARGET}/update.sh" "${TARGET}/doctor.sh"
chmod 755 "${TARGET}/scripts/build-release.sh" "${TARGET}/orchestrator/launchers/agentdeck-orch"

# Reproducible tar.gz (sorted, normalized mtime & owner)
tar --sort=name --mtime='UTC 2026-01-01' --owner=0 --group=0 --numeric-owner \
  -C "$STAGE" -czf "${DIST_DIR}/${PKG_NAME}.tar.gz" "${PKG_NAME}"

# Zip archive (-X strips Unix UID/GID/timestamp extra fields so no host metadata leaks)
(cd "$STAGE" && zip -q -r -X "${DIST_DIR}/${PKG_NAME}.zip" "${PKG_NAME}")

# Verify archive metadata privacy (zero personal UID/GID/uname/gname/PAX/ZIP extra fields)
python3 - "${DIST_DIR}/${PKG_NAME}.tar.gz" "${DIST_DIR}/${PKG_NAME}.zip" <<'PYEOF'
import sys, tarfile, zipfile
with tarfile.open(sys.argv[1], "r:gz") as tf:
    for m in tf.getmembers():
        assert (m.uid, m.gid, m.uname, m.gname) == (0, 0, "", ""), f"Non-neutral tar owner on {m.name}: {(m.uid, m.gid, m.uname, m.gname)}"
        assert not m.pax_headers, f"PAX headers present on {m.name}"
        assert not m.name.startswith("/") and ".." not in m.name.split("/"), f"Unsafe tar path: {m.name}"
with zipfile.ZipFile(sys.argv[2], "r") as zf:
    for zi in zf.infolist():
        assert not zi.extra, f"ZIP extra field present on {zi.filename}"
        assert not zi.comment, f"ZIP comment present on {zi.filename}"
        assert not zi.filename.startswith("/") and ".." not in zi.filename.split("/"), f"Unsafe zip path: {zi.filename}"
print("Archive metadata privacy verification: PASS (0 UID/GID/extra leaks)")
PYEOF

# Checksums
(cd "$DIST_DIR" && sha256sum "${PKG_NAME}.tar.gz" "${PKG_NAME}.zip" > SHA256SUMS)

echo "Built release artifacts:"
ls -lh "${DIST_DIR}/${PKG_NAME}.tar.gz" "${DIST_DIR}/${PKG_NAME}.zip" "${DIST_DIR}/SHA256SUMS"
cat "${DIST_DIR}/SHA256SUMS"
