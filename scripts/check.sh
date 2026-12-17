#!/usr/bin/env bash
# The one entry point for every check. CI, the pre-commit hook and make check all call this.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 tools/run_checks.py "$@"
