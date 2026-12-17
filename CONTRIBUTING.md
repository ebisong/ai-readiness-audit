# Contributing

Thanks for helping. This project audits whether automated checks constrain AI coding agents, so it holds itself to the same standard.

1. **Set up:** `make setup` installs ruff and vulture and turns on the pre-commit hook (`.githooks/pre-commit`).
2. **Plan the test first.** For a scoring change, add or extend a fixture in `regression-fixtures/` (a JSON file of files plus commit history, built into a real git repo at test time by `tests/fixture_builder.py`) and the expectation in `tests/test_regression_fixtures.py`.
3. **Change the code.** Keep the layers in `docs/adr/0002-module-boundaries.md`. Standard library only.
4. **Run `make check`.** CI runs the same `scripts/check.sh` on every pull request and push. It fails if any expected check is missing or skipped, not only if one fails.
5. **Re-measure.** If scores can move, re-run the audit on expressjs/express and honojs/hono, update `ai-readiness-audit/benchmarks.json` and the README from the real numbers, and regenerate `examples/` with `render_report.py`.
6. **Open a pull request** using the template. Keep it small.

## What the checks are

| Check | Tool | Why |
| --- | --- | --- |
| Lint and format | ruff | Mechanical mistakes and unused imports never reach review. |
| Dead code | vulture | Unused functions and variables fail the build. |
| Complexity | ruff C90 | New functions stay below the ratchet in `pyproject.toml`. |
| Architecture | `tools/arch_check.py` | Standard library only, no network, layers only depend one way. |
| Size budget | `tools/size_budget.py` | Warn above 300 lines, fail above 500. |
| Wiring | `tools/verify_wiring.py` | CI and the hook really run the checks and can't soft-fail. |
| Tests | unittest | Unit tests, regression fixtures and planted violations that prove each guard fails when it should. |
