> **SAMPLE REPORT.** This is a sample produced from the public repository [expressjs/express](https://github.com/expressjs/express) (shallow clone, last 500 non-merge commits, 2021-08-12 to 2026-11-03) to show what the skill produces. It is not a client result. Express is an open-source library, not a small company's product, so some checks (for example environment setup) matter less there than in a product codebase.

# AI-readiness audit: expressjs/express

_Generated 17 Dec 2026 by the ai-readiness-audit skill. Read-only: no code was changed and no data was sent anywhere. Tests were not run: not measured._

## Executive summary

### The three headline checks

| Question | Answer | Why |
| --- | --- | --- |
| Do you have an agent system or harness where each agent knows its job and can check its own work? | **No** | No CLAUDE.md, AGENTS.md, rules, role files, briefs or subagent definitions were found (scores.headline_questions[0]). |
| Can you spin up the application in an environment? | **Partial** | The README has a setup section, but there is no container setup, Makefile or setup script, and no .env.example (scores.headline_questions[1], method.environment). Express is a library installed into other apps, so this matters less here. |
| Do you have CI? | **Partial** | CI configuration exists (5 workflow files) and runs on pull requests. Whether CI must pass before merge: not measured (scores.headline_questions[2]). |

### Score

- **Overall: 45/100 (grade D)**, from 15/33 points.
- **Enforcement score: 60/100.** Tests, lint and CI are solid; architecture-level checks are missing.

| Area | Type | Score |
| --- | --- | --- |
| Agent harness and worker briefs | guidance | 0/3 |
| Boundary policy recorded in ADRs | guidance | 0/3 |
| Deterministic architecture enforcement | enforcement | 0/3 |
| Proof the guard works | enforcement | 0/3 |
| Tests an agent can run and must pass | enforcement | 3/3 |
| Linters, formatters and strict type checks | enforcement | 3/3 |
| Pre-commit hooks and CI gates | enforcement | 3/3 |
| Runnable development environment | environment | 1/3 |
| Context reduction: file-size budgets and folder structure | context | 1/3 |
| Specs, docs and ADRs that pin intent | guidance | 1/3 |
| Small-change and review discipline | process | 3/3 |

### Top 3 risks (in business terms)

1. **An agent has no written brief.** There are no agent instructions or role briefs, so an AI coding agent guesses the project's commands and limits. Mistakes are caught later, by people, which slows shipping (scores.areas[agent_harness]).
2. **Nothing checks architecture boundaries.** No architecture check or contract tests were found, so an agent can add imports across module boundaries without anything catching it until a bug shows up (scores.areas[architecture_enforcement]).
3. **The riskiest files are large.** `lib/response.js` is 1,050 lines, changed 45 times in the analysed history and touched by 18 fix commits. Large, frequently changed files are where agent edits are most likely to break things (hotspots.top_risk_files).

### Top 3 quick wins

1. Add a short `CLAUDE.md` (or `AGENTS.md`) that names the real check commands (` npm test `, ` npm run lint `), says they must pass, and lists what the agent must not touch.
2. Add a pre-commit hook (or an agent hook) that runs lint and tests before changes are committed, so mistakes are caught locally in seconds.
3. Add an architecture check such as dependency-cruiser with rules for allowed imports, and run the same command in CI and in the local gate.

## Detailed findings for engineers

### Agent harness and worker briefs (guidance): 0/3
- Evidence: no instruction files, role or brief files, or subagent definitions (method.agent_harness).
- Gap: the agent gets no repo-specific instructions, so it guesses the commands, conventions and limits.
- Note: instructions are guidance only; they never count as enforcement.
- Principle: context engineering, Birgitta Böckeler (Thoughtworks), "Context Engineering for Coding Agents".

### Boundary policy recorded in ADRs (guidance): 0/3
- Evidence: 0 ADR files (method.boundary_policy.adr_count).
- Gap: no ADR records the boundary policy, so nothing written tells the agent which dependency directions are allowed.
- Not measured: whether a recorded boundary policy is sound (needs human review).
- Principle: Architecture Decision Records, Martin Fowler; architecture characteristics, Richards and Ford, *Fundamentals of Software Architecture*.

### Deterministic architecture enforcement (enforcement): 0/3
- Evidence: no boundary tool configs, architecture-check commands or scripts; no contract test signals (method.enforcement).
- Gaps: the agent can add imports across subsystem boundaries and nothing catches it; no contract tests, so a fake can drift from the real adapter.
- Not measured: whether port types expose only permitted capabilities; whether check settings are protected from agent edits; whether missing config fails rather than passes.
- Principle: fitness functions, Ford, Parsons and Kua, *Building Evolutionary Architectures*; "architecture fitness harness", Böckeler, "Harness engineering for coding agent users".

### Proof the guard works (enforcement): 0/3
- Evidence: no tests of architecture checks and no planted-violation fixtures (method.guard_proof).
- Gap: nothing tests the checks themselves, so a guard that silently stopped working would go unnoticed.

### Tests an agent can run and must pass (enforcement): 3/3
- Evidence: 92 test files; test command `mocha --require test/support/env --reporter spec --check-leaks test/ test/acceptance/`; CI mentions tests; test-to-source line ratio 3.49 (tests).
- Principle: self-testing code and the test pyramid, Martin Fowler.

### Linters, formatters and strict type checks (enforcement): 3/3
- Evidence: `.eslintrc.yml` and `npm run lint`; `.editorconfig`; CI runs lint. Strict typing: none (JavaScript codebase) (code_health, agent_constraints.type_strictness).
- Gap: type checking is missing, so type errors from agent edits may slip through.

### Pre-commit hooks and CI gates (enforcement): 3/3
- Evidence: CI exists and runs on pull requests; no CI step is allowed to fail silently. No git hooks or agent hooks (method.enforcement, agent_constraints.ci_gates).
- Gap: nothing checks the agent's changes locally before they are committed or before the agent finishes.
- Not measured: whether branch protection requires CI to pass before merge.
- Principle: Continuous Integration, Martin Fowler.

### Runnable development environment (environment): 1/3
- Evidence: README setup section only (method.environment).
- Not measured: whether the environment actually starts.

### Context reduction: file-size budgets and folder structure (context): 1/3
- Evidence: 7 product source files; median 271 lines; 3 of 7 files over 300 lines and over 500 lines; max folder depth 5 across 68 folders (method.context_size). Budgets: 300 lines soft, 500 hard.
- Note: size limits are about agent context, not boundary correctness.

### Specs, docs and ADRs that pin intent (guidance): 1/3
- Evidence: `Readme.md`, 282 lines, covers install and tests. No ADRs, PR template, issue templates or contributing guide in the repository (docs).

### Small-change and review discipline (process): 3/3
- Evidence: median 6 lines changed per commit; 1.2% of commits over 500 lines; 60% of commits linked to a pull request; no vague commit messages (delivery).
- Not measured: whether pull requests were actually reviewed and approved.

### Hotspots: where agent edits are most likely to break things

| File | Changes in window | Lines | Fix commits touching it |
| --- | --- | --- | --- |
| lib/response.js | 45 | 1050 | 18 |
| lib/application.js | 14 | 631 | 2 |
| lib/request.js | 10 | 527 | 6 |
| lib/utils.js | 14 | 271 | 3 |

19.2% of analysed commits look like fixes (hotspots.share_fix_like_commits). Principle: technical debt interest is paid when changing the affected code, Martin Fowler, "TechnicalDebt".

### Possible committed secrets
None found (code_health.possible_committed_secrets).

### Not measured
- Whether branch protection requires CI to pass before merge.
- Whether pull requests were actually reviewed and approved.
- Whether the environment actually starts.
- Whether tests pass (tests were not run).
- Port capability limits and protection of check settings.

## 30-day suggested plan

- **Week 1:** Add a pre-commit hook that runs `npm run lint` and `npm test`. Confirm in repository settings that CI must pass before merge.
- **Week 2:** Add dependency-cruiser with import rules for `lib/`, and run `npm run arch:check` in CI and in the hook.
- **Week 3:** Write `CLAUDE.md` that points to those commands and states boundaries. Add a PR template asking how a change was verified.
- **Week 4:** Add tests of the architecture check with planted violations (a forbidden import, a re-export bypass). Plan gradual refactoring of `lib/response.js` behind its existing tests, in the spirit of Branch by Abstraction (Martin Fowler).

---
Want a second opinion on these results? Eban Bisong, former VP of Engineering, does fixed-price AI-readiness audits for small software teams: bisongventures.com
