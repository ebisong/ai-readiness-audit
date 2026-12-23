# ADR 0002: Module boundaries, dependency direction and budgets

Status: accepted (helper 4.0.0).

## Context
Helper 3.1.0 was one 2,000-line file. An agent editing it had to read all of it, and nothing stopped measuring code from reaching into report code or the network.

## Decision
The package `aira/` is split into layers with one permitted dependency direction:

- **measure** (`common`, `gitstats`, `generated`, `workflows`, `ciparse`, `citrace`, `cicommands`, `ciyaml`, `citests`, `shell`, `sourcetext`, `packages`, `testcommands`, `inlinetests`, `agent_hooks`, `signals`, `method_signals`, `repo_docs`, `hygiene`, `knip_run`, `flow`, `secrets`, `raw`) reads files and git history.
- **score** (`checks`, `score_base`, `score_method`, `risks`, `fixes`, `hold_up`, `fix_library_*`, `fix_snippets`) turns measurements into scores, ranked gaps and the fix plan. It does not read the repository.
- **report** (`report_model`, `render_*`) works only from the JSON. It can't import measure or score code, so a report can never compute a number of its own.
- **entry** (`main`) wires measure and score together.

Capabilities are limited: only `common` (git reads) and `knip_run` (opt-in) may start processes; no module may import a network library or anything outside the standard library. A new module must be assigned to a layer in `tools/arch_check.py`, which runs in CI and in the pre-commit hook and fails on any violation. Planted violations in `tests/fixtures/planted-violations/` prove the check fails.

Budgets: files warn above 300 lines and fail above 500 (`tools/size_budget.py`). Function complexity is capped at 30 (ruff C90). One older function, `_collect_raw`, is above the cap and carries a `noqa` until it is split; migrated code may not regress.

## Consequences
An agent changing the report reads only report modules. A change that would let the renderer compute a score, or the audit touch the network, fails the build instead of relying on review.
