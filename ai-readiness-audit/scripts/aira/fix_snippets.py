"""ai-readiness-audit helper: shared snippet text used by the fix libraries."""

CI_JS = """
name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 20, cache: npm }
      - run: npm ci
      - run: npm run lint
      - run: npm run typecheck
      - run: npm test
"""


CI_PY = """
name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r requirements-dev.txt
      - run: ruff check . && ruff format --check .
      - run: pytest -q
"""


CI_GO = """
name: ci
on:
  pull_request:
  push:
    branches: [main]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with: { go-version: stable }
      - run: go vet ./...
      - uses: golangci/golangci-lint-action@v6
      - run: go test ./...
"""


WF = ".github/workflows/ci.yml"


STOP_HOOK = """
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "npm run check >&2 || exit 2" } ] }
    ]
  }
}
"""


HUSKY = """
# npm i -D husky && npx husky init, then put this in .husky/pre-commit
npm run lint
npm run typecheck
npm test -- --run
"""


PRECOMMIT_PY = """
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.9
    hooks:
      - id: ruff
      - id: ruff-format
  - repo: local
    hooks:
      - id: tests
        name: tests
        entry: pytest -q
        language: system
        pass_filenames: false
"""


DEVCONTAINER = """
{
  "name": "app",
  "image": "mcr.microsoft.com/devcontainers/%s",
  "postCreateCommand": "%s",
  "forwardPorts": [3000]
}
"""


SIZE_BUDGET = r"""
#!/usr/bin/env bash
# scripts/size-budget.sh: fail when a source file passes 500 lines, warn above 300.
set -euo pipefail
fail=0
while IFS= read -r f; do
  n=$(wc -l < "$f")
  if [ "$n" -gt 500 ]; then echo "FAIL $f: $n lines (hard budget 500)"; fail=1
  elif [ "$n" -gt 300 ]; then echo "warn $f: $n lines (soft budget 300)"; fi
done < <(git ls-files '*.ts' '*.tsx' '*.js' '*.py' '*.go' | grep -vE '(^|/)(dist|build|vendor|node_modules)/|\.min\.')
exit $fail
"""


CLAUDE_MD = """
# CLAUDE.md

## What this repo is
One paragraph: what the product does and who uses it.

## Commands (run these before you say you're done)
- npm run lint
- npm run typecheck
- npm test
- npm run arch   (boundary check)

## Boundaries
- Code in src/core must not import from src/adapters. Use the ports in src/core/ports.
- Never edit generated files (dist/, *.gen.ts) or lockfiles by hand.
- Never commit secrets or .env files.

## Definition of done
All commands above pass, new behaviour has a test, and the change is under about 300 lines.
"""


AGENT_ROLE = """
---
name: %s
description: %s
tools: Read, Grep, Glob, Bash
---
%s
Run npm run check before you report. Report only concrete findings with file and line.
"""


ADR = """
# ADR 0001: %s

Date: YYYY-MM-DD. Status: accepted.

## Context
%s

## Decision
%s

## Consequences
What gets easier, what gets harder, and which automated check enforces this.
"""


ADR_FIRST = ADR % (
    "Record architecture decisions",
    "Decisions are made in chat and lost.",
    "We record significant decisions as numbered ADRs in docs/adr.",
)
