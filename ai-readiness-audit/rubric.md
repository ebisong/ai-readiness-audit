# Scoring rubric

The script `scripts/collect_stats.py` applies this rubric and writes the result to `scores` in its JSON output. Claude must not recompute or change scores.

Core question: **how well does this repository constrain and verify an AI coding agent's work with deterministic, automated checks?**

Guidance (instructions, briefs, ADRs, specs) and enforcement (checks that fail a build or block a commit) are scored separately. Instruction files never count as enforcement.

## Three headline questions

These open the executive summary. Each is answered **yes**, **partial** or **no** from script evidence.

| # | Question | yes | partial | no |
| --- | --- | --- | --- | --- |
| 1 | Do you have an agent system or harness where each agent knows its job and can check its own work? | Agent instruction files (CLAUDE.md, AGENTS.md, rules) exist, **and** role files, briefs or subagent definitions exist (or at least two roles such as spec writer, test planner, planner, builder, reviewer are named), **and** the instructions name check commands or say checks must pass | Some agent instructions, role files or briefs exist, but not all of the above | No agent instruction files, role files or briefs |
| 2 | Can you spin up the application in an environment? | At least 3 of these 4: container setup (docker-compose, Dockerfile, devcontainer); Makefile, task runner or setup script; `.env.example`; seed data, setup notes in the README, or pinned tool versions | 1 or 2 of the 4 | None |
| 3 | Do you have CI? | Not given from repository files alone, because merge gating is a hosting setting | CI configuration exists | No CI configuration |

For question 3 the report always states whether CI runs on pull requests, and writes "merge gating: not measured" because branch protection rules are not stored in the repository.

## Eleven areas, 0-3 points each

Each area earns points from fixed checks (listed in `scores.areas[].checks`) and is capped at 3.

| Area | Kind | What earns points |
| --- | --- | --- |
| Agent harness and worker briefs | guidance | Instruction files exist; role, brief or subagent files exist; at least two roles identified; instructions name check commands. Capped at 2 if instructions name commands that do not exist in the repo. |
| Boundary policy recorded in ADRs | guidance | ADR files exist; ADRs mention boundaries; ADRs mention ports, adapters, dependency injection, dependency directions, consumer-owned ports or capabilities |
| Deterministic architecture enforcement | enforcement | Boundary or architecture-check tools (dependency-cruiser, import-linter, ArchUnit, eslint boundaries, madge, deptrac, packwerk and similar) or an architecture-check command/script, including custom checks found by tracing CI and hook commands into package.json scripts and repo-local files (keywords: arch, boundary, ports, layer, import rules, no-restricted-imports, custom eslint rules); that check runs in CI on pull requests (a check that runs only on a schedule does not count); it runs in a local or agent gate; contract test signals |
| Proof the guard works | enforcement | Tests of the architecture checks themselves; planted-violation fixtures (file-name signals) |
| Tests an agent can run and must pass | enforcement | Test files exist; a test command or config exists; CI mentions tests; test-to-source line ratio at least 0.5 |
| Linters, formatters and strict type checks | enforcement | Lint config or script; formatter config or script; CI runs lint; strict typing |
| Pre-commit hooks and CI gates | enforcement | CI exists; CI runs on pull requests; git hooks or agent hooks exist (including agent hooks in `.claude/settings*.json`, `.cursor/hooks.json` and plugin `hooks/` folders); no gate-like CI step (test, lint, typecheck, build, arch, check) is allowed to fail. Reporting steps (issues, comments, reports) allowed to fail are listed as informational only |
| Runnable development environment | environment | The four signals in headline question 2 |
| Context reduction: file-size budgets and folder structure | context | Median product source file at most 150 lines; at most 10% of files over 300 lines; at most 2% over 500 lines; folder depth at most 8 |
| Specs, docs and ADRs that pin intent | guidance | README of at least 30 lines; ADR or architecture docs; PR or issue templates; docs folder or contributing guide |
| Small-change and review discipline | process | Median commit at most 100 source lines changed; at most 5% of commits over 500 source lines; at least 50% of commits linked to a pull request; at most 10% vague commit messages. Commit sizes and file-size budgets exclude generated files (see below) |

**File-size budgets:** 300 lines is the soft budget and 500 lines the hard budget. These are defaults chosen for this audit. Size limits are about keeping an agent's context small, not about boundary correctness; boundaries are judged by independent behaviour and limited capabilities.

## Overall score

- Overall = round(100 × points earned ÷ maximum points), excluding any area marked not measured. Maximum is 33 when all 11 areas are measured.
- Grade: A 85-100, B 70-84, C 55-69, D 40-54, F below 40.
- **Enforcement score** = the same calculation over enforcement areas only. It shows how much of an agent's output is checked by machines.

## Gaps

Each unmet check produces a gap written as what the agent can currently break without anything being caught, for example "The agent can add imports across subsystem boundaries ... and nothing catches it." Gaps are ranked with enforcement gaps first.

## Always "not measured"

- Whether branch protection requires CI to pass before merge.
- Whether pull requests were actually reviewed and approved.
- Whether the development environment actually starts.
- Whether public port types expose only permitted capabilities.
- Whether check settings are protected from agent edits.
- Whether planted violations really fail their check (the audit does not run tests).

## Generated files (helper 3.1.0)

File-size budgets, hotspots and commit-size stats exclude generated files. A file is treated as generated when it is marked `linguist-generated`, `linguist-vendored` or `-diff` in `.gitattributes`; is a lockfile; is compiled output in a build or vendor directory (dist, out, .next, coverage, vendor, node_modules; build/ and target/ only for compiled .js/.css/.map files, because some repos keep hand-written build scripts there); has a minified, bundled or generated file name; has a generated or bundle header; or has very long lines (over 1,000 characters). `generated_files` lists what was excluded and why, and both raw and source-only commit-size numbers are reported.
