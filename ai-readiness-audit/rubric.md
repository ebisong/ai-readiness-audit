# Rubric (helper 4.1.0)

The script `scripts/collect_stats.py` applies this rubric. It is documented here so you can explain scores and fall back to it if the script can't run. Every check has a stable id (in brackets) that keys the fix library.

## Headline questions (yes / partial / not tested / no)

| # | Question | Yes | Partial |
| --- | --- | --- | --- |
| 1 | Agent harness: does each agent know its job and how to check its work? | Tests exist, plus instruction files, role briefs or subagents, and instructions that name check commands or say checks must pass | Instruction files or role files, but something on the "yes" list is missing |
| 2 | Can the app be started in a known environment? | Never, because the audit doesn't start the app. "Not tested" when it finds 3 or 4 of: container setup, Makefile or setup script, `.env.example`, seed data or setup notes or pinned tool versions | 1 or 2 of those |
| 3 | CI: do checks run on every change? | Never from repo files alone, because merge gating is a hosting setting (not measured) | CI configuration exists |

## Areas (0-3 each; points above 3 are capped)

| Area | Kind | Checks (points) |
| --- | --- | --- |
| Agent harness and worker briefs | guidance | instruction files (1) [harness.instructions]; role or subagent files (1) [harness.roles]; two or more roles (1) [harness.two_roles]; check commands named (1) [harness.check_commands]. Capped at 2 if instructions name commands that don't exist |
| Boundary policy recorded in ADRs | guidance | ADRs exist (1) [policy.adrs]; an ADR covers boundaries (1) [policy.boundary_adr]; ports, adapters, injection, direction or capabilities described (1) [policy.boundary_topics] |
| Deterministic architecture enforcement | enforcement | boundary check exists, found by name or by tracing CI and hooks (1) [arch.check_exists]; runs in pull-request CI (1) [arch.in_ci]; runs in a local or agent gate (1) [arch.in_local_gate]; contract tests (1) [arch.contract_tests]. Schedule-only checks don't count as CI gates |
| Proof the guard works | enforcement | tests of the checks (2) [proof.tests_of_checks]; planted-violation fixtures (1) [proof.planted_violations] |
| Tests an agent can run and must pass | enforcement | test files, or source files with tests inside them (1) [tests.files]; one test command (1) [tests.command]; a CI command runs tests, traced through scripts (1) [tests.ci]; test-to-source line ratio at least 0.5 (1) [tests.ratio]. With no test files the area scores 0 |
| Linters, formatters and strict type checks | enforcement | lint config (1) [static.lint]; formatter (1) [static.format]; CI runs lint (1) [static.lint_in_ci]; strict typing (1) [static.strict_types] |
| Code hygiene guards (new in 4.0.0) | enforcement | a dead-code, unused-dependency, duplication or complexity tool is configured (1) [hygiene.tool]; one runs in a pull-request CI step that fails the build (1) [hygiene.in_pr_ci]; one runs in a git or agent hook (1) [hygiene.in_local_gate]; at least two of the four categories are gated (1) [hygiene.two_categories] |
| Pre-commit hooks and CI gates | enforcement | CI config (1) [gates.ci]; CI on pull requests (1) [gates.ci_on_pr]; git or agent hooks (1) [gates.hooks]; no gate step allowed to fail (1) [gates.no_soft_fail] |
| Development environment setup files | environment | container or devcontainer (1) [env.container]; Makefile, task runner or setup script (1) [env.runner]; `.env.example` (1) [env.example]; seed data, setup notes or pinned versions (1) [env.reproducible] |
| Context reduction | context | median product file at most 150 lines (1) [context.median]; at most 10% over 300 lines (1) [context.soft_budget]; at most 2% over 500 lines (1) [context.hard_budget]; folder depth at most 8 (1) [context.depth] |
| Specs, docs and ADRs that pin intent | guidance | README of 30+ lines (1) [specs.readme]; ADR or architecture docs (1) [specs.adr]; PR or issue templates (1) [specs.templates]; docs folder or CONTRIBUTING (1) [specs.docs] |
| Small-change and review discipline | process | median source commit at most 100 lines (1) [review.median_size]; at most 5% of commits over 500 lines (1) [review.large_commits]; at least half linked to a pull request (1) [review.pr_linked]; at most 10% vague messages (1) [review.messages] |

All 12 areas weigh the same. Code hygiene guards was added as its own area rather than folded into static checks because it asks a different question (does something stop an agent leaving clutter behind?), and equal weights keep the score easy to explain.

## Code hygiene guards: what counts

- **Tools by command:** knip, ts-prune, ts-unused-exports, unimported, depcheck, deptry, cargo-udeps, cargo-machete, jscpd, vulture, deadcode (Go), staticcheck, radon, xenon, lizard, gocyclo, gocognit.
- **Linter rules:** ESLint `complexity`, `max-lines`, `max-lines-per-function`, `max-depth`, `max-statements`, sonarjs cognitive complexity and duplication rules, unused-imports; ruff `C90`/`PLR091x`; flake8 `max-complexity`; golangci-lint `unused`, `dupl`, `gocyclo`, `gocognit`, `cyclop`, `funlen`. They count only when set to error, because warnings don't fail the build, and only where the linter actually runs.
- **Where it runs:** CI run steps and hook files are traced through package scripts, make targets, repo-local scripts and lint-staged, the same way as architecture checks. A step marked continue-on-error or ending in `|| true` is listed but does not count.
- **Optional knip run:** only with the user's permission, `--run-knip` runs a locally installed knip (`npx --no-install`) and reports counts. It is never scored, so scores stay the same with or without it.

## Overall score

- Overall = round(100 × points ÷ maximum points), excluding areas marked not measured. Maximum is 36 when all 12 areas are measured.
- Grade: A 85-100, B 70-84, C 55-69, D 40-54, F below 40. With source files but no automated tests, the grade is at most D and the report says why.
- **Enforcement score:** the same calculation over enforcement areas only (architecture enforcement, proof, tests, static checks, code hygiene guards, gates).

## Top risks and fix plan

- **Top risks:** problems measured in this repository first, in this order: no tests; a likely secret key; no CI, or tests CI never runs, or CI that skips pull requests; private-looking settings files; checks allowed to fail; a test-to-source ratio under 0.5; a file over 500 lines that changed at least 5 times and in at least 2% of the commits read; at least 15% of commits over 500 lines. Any places left go to the areas with the lowest score (enforcement first on ties). Each area gets one place at most. See `docs/adr/0003-say-what-was-not-checked.md` in the repository.
- **Fix plan:** every failed check, starting with the top risks and then enforcement, with a ready-to-paste fix from the library in `scripts/aira/fix_library_*.py`, chosen for the repo's main language (JavaScript/TypeScript, Python, Go, or generic). Same failed checks, same plan.

## Possible committed secrets

Listed in both reports by path and line, never by value, and not scored. "Likely" means a known key format or a private-looking file in product code. Matches in docs, samples and tests, loose matches, placeholders, local database passwords, secret files that hold only templates, and settings meant for the browser are "worth a look". A clean scan is not proof there are no secrets.

## Where pull request time goes

Optional, never scored. `scripts/aira/flow.py` splits the time each merged pull request was open, leaving out any time it was a draft:

- **Review:** time that ended with a review by someone other than the author.
- **Rework:** time that ended with a commit. Merging main into the branch doesn't count. A rebase resets commit times, so it can.
- **Checks:** hours after the last commit when a check was running, or until the first review bot answered. A check run again days later counts only the hours it ran.
- **Merge:** the rest, up to the merge.

It reads the 30 merged pull requests with the latest activity, because GitHub can't sort by merge date. For each one it reads up to 50 commits, 30 reviews, 40 checks and 20 changes to or from draft, and the report counts any that had more. Older-style commit statuses carry no times, so the report counts them and says so. It needs at least 10 merged pull requests. Dependency-bot updates are left out, and so is the slowest tenth, because one forgotten pull request could decide the result. The largest share is the hold-up, with two exceptions. If half the pull requests merge within an hour, they are not the hold-up. If rework is largest and at least a third of the small changes (200 lines or fewer) touch 5 or more files, the hold-up is spread-out code. These cutoffs are a judgment. See `docs/adr/0004-pull-request-timing-is-opt-in.md` in the repository.

## Generated files

File-size budgets, hotspots and commit-size stats exclude generated files: `.gitattributes` `linguist-generated`, `linguist-vendored` or `-diff`; lockfiles; compiled output in build or vendor folders; minified, bundled or generated file names; generated headers; lines over 1,000 characters. Both raw and source-only numbers are reported. A `scripts/` folder counts as product code when it holds most of the code and there is no `src/`, `lib/` or similar source root.

## Always "not measured"

- Whether branch protection requires CI to pass before merge.
- Whether pull requests were reviewed and approved.
- Whether the environment actually starts, and whether tests pass.
- Whether public port types expose only permitted capabilities, and whether check settings are protected from agent edits.
- Whether planted violations really fail their check.
- Time spent before a pull request opens, and pull request timing at all unless the user allowed the optional export.
- Dead-code and unused-dependency counts, unless the user allowed the optional knip run.
