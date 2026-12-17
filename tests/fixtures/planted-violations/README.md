# Planted violations

Each file here breaks one of this repository's guards on purpose. `tests/test_guards.py` runs the guard against it and requires a failure, which proves the guard works. Lint and dead-code checks exclude this folder.

- `arch_pkg/aira/`: a network import, a third-party import, a process call outside the allowed modules, a report module importing a measure module, and a module with no layer.
- `wiring/soft-fail/`: CI runs the checks but lets the step fail.
- `wiring/missing-check/`: CI and the hook skip `scripts/check.sh`.
- `hygiene/`: dead code that vulture must flag and an unused import ruff must flag.
