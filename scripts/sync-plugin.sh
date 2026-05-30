#!/usr/bin/env bash
# Sync src/nrev_tenant_mcp/ → plugins/nrev-tenant/mcp/nrev_tenant_mcp/
#
# The repo serves two install paths:
#   1. Engineering team: pip install -e . from the repo root (uses src/)
#   2. Delivery team:    /plugin install nrev-tenant@nrev-tenant (uses plugins/nrev-tenant/mcp/)
#
# src/ is the source of truth. This script keeps the plugin copy fresh.
# Run before tagging a release.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/src/nrev_tenant_mcp"
DST="$ROOT/plugins/nrev-tenant/mcp/nrev_tenant_mcp"

[ -d "$SRC" ] || { echo "ERROR: source dir not found: $SRC" >&2; exit 1; }

mkdir -p "$DST"
# Wipe dst first to catch removed files; then copy fresh
rm -rf "$DST"
cp -R "$SRC" "$DST"

# Strip __pycache__ if any sneaked in
find "$DST" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

# Stamp the plugin pyproject.toml with the current package version
VER="$(grep -E '^__version__' "$SRC/__init__.py" | sed -E 's/.*"([^"]+)".*/\1/')"
[ -n "$VER" ] || { echo "ERROR: could not read __version__ from $SRC/__init__.py" >&2; exit 1; }

PYPROJECT="$ROOT/plugins/nrev-tenant/mcp/pyproject.toml"
if [ -f "$PYPROJECT" ]; then
  sed -i.bak -E "s/^version = \".*\"/version = \"$VER\"/" "$PYPROJECT" && rm "$PYPROJECT.bak"
  echo "✓ Synced src/ → plugins/nrev-tenant/mcp/nrev_tenant_mcp/ (version $VER)"
else
  echo "✓ Synced src/ → plugins/nrev-tenant/mcp/nrev_tenant_mcp/ (no pyproject.toml found to stamp)"
fi
