# CLAUDE.md

The same instructions as AGENTS.md, kept in both files so every agent sees them.

This repository is the AI Readiness Audit, a Claude Code skill. The skill folder is `ai-readiness-audit/`; its code lives in `ai-readiness-audit/scripts/` (entry points `collect_stats.py` and `render_report.py`, package `aira/`).

## Commands
- `make setup`: install ruff and vulture, turn on the pre-commit hook.
- `make check` (same as `scripts/check.sh`): every check. It must pass before you say you're done.
- `make test`: unit tests and regression fixtures only.
- `make selfaudit`: run the audit on this repository and render the reports into /tmp.

## Hard rules
- The scripts measure and score. Claude only explains and cites. Never add a step where Claude estimates a number; write "not measured" instead.
- The skill must run with Python 3.8+ and the standard library only. The scripts never use the network; `tools/arch_check.py` enforces this. The one network step is the opt-in `gh` query in SKILL.md (`docs/adr/0004`).
- Keep the layers: measure modules never import score or report modules; the report layer works only from the JSON. See `docs/adr/0002-module-boundaries.md`.
- Output must be deterministic: same repository state, same JSON and reports. No timestamps in the reports.
- Every scoring change needs a regression fixture (`regression-fixtures/*.json`) and an assertion in `tests/test_regression_fixtures.py`.
- Never invent numbers. Scores in the README, benchmarks and examples must come from real runs.
- Keep files under 300 lines where you can; 500 is the hard limit and the build fails above it.
- Do not describe readers by their technical level or AI experience, and do not name the author's past employers or private projects.

## Boundaries
- Do not edit `examples/` by hand; they are rendered from real runs.
- Do not loosen a check to make it pass. Fix the code, or record the exception and its reason in an ADR.
