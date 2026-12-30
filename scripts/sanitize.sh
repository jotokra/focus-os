#!/usr/bin/env bash
# Personal-info and secret tripwire for public open-source releases.
set -euo pipefail

cd "$(dirname "$0")/.."

PATTERN='(/Users/jay|mini\.lan|192\.168\.1\.185|100\.103\.|personal-autonomy-os|jkrauss|Steuerberater|tank-live|agent-secret|\.hermes/AGENTS)'

if git grep -nE "$PATTERN" -- ':!scripts/sanitize.sh' >/dev/null 2>&1; then
  echo "ERROR: Personal or private infrastructure strings found in tracked files:" >&2
  git grep -nE "$PATTERN" -- ':!scripts/sanitize.sh' >&2
  exit 1
fi

echo "sanitize.sh: clean (no personal info or private hostnames detected)"
