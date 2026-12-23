# AI-readiness report: expressjs/express

_Commit 43fca52d28a4 (2026-11-03), 216 files, 500 commits analysed, helper 4.2.0. Runs entirely on your machine. No code leaves it._

**Sample report: the public expressjs/express repository, measured with helper 4.2.0. Notes labelled Claude's were written for this sample.**

## One-page summary

**Score: 42/100 (grade D).** Enforcement score: 50/100 (the share of AI work checked by machines, not people).

Important parts of an AI agent's work here are checked only by people, if at all.

> **Claude's summary of the measured data:** Express has a strong safety net for behaviour: 92 test files, lint and tests in CI on every pull request, and small commits (scores.areas[tests], scores.areas[gates], scores.areas[change_review]). What it lacks is anything that tells an AI agent how this codebase works or stops it from tangling modules or leaving clutter behind: there are no agent instructions, no recorded boundary rules, and no architecture or hygiene checks (scores.areas[agent_harness], scores.areas[architecture_enforcement], scores.areas[code_hygiene_guards]).

| Question | Answer | What it means |
| --- | --- | --- |
| Do your AI agents know their job and how to check their own work? | **no** (RED) | No. Agents get no repo-specific instructions, so they guess how this codebase works. |
| Can the app be started the same way on any machine? | **partial** (AMBER) | Not fully, and not tested. Some setup files are missing, and this audit never starts the app. |
| Do automatic checks run on every change (CI)? | **partial** (AMBER) | Partly. CI (continuous integration: checks that run on every change) exists. Whether it must pass before a merge is a GitHub setting this audit can't see. |

### Top 3 risks

1. **A very large file keeps being changed, so a lot of the work runs through one place.**
   - Shipping speed: People and AI agents have to read all of it for each change, and they get in each other's way.
   - Breakage: A mistake in this file can affect many features at once.
   - Evidence: lib/response.js has 1050 lines and changed in 45 of the last 500 commits. (Context reduction: file-size budgets and folder structure, 1/3, check context.hotspot)
2. **No automatic check keeps the parts of the system separate.**
   - Shipping speed: Parts become tangled, so each change touches more code and takes longer.
   - Breakage: An AI agent can wire parts together that should stay apart, and the damage spreads.
   - Evidence: The agent can add imports across subsystem boundaries, or reach storage or production adapters indirectly, and nothing catches it. (Deterministic architecture enforcement, 0/3, check arch.check_exists)
3. **Nothing stops unused code, unused packages or overly complex functions from piling up.**
   - Shipping speed: Every agent session adds a little clutter, and the codebase slowly gets harder and slower to change.
   - Breakage: Unused packages and copied code hide bugs and widen the security surface.
   - Evidence: No dead-code, unused-dependency, duplication or complexity tool is set up, so an agent can leave unused code and copies behind and nothing notices. (Code hygiene guards (dead code, unused dependencies, duplication, complexity), 0/3, check hygiene.tool)

### Do these first

1. Split lib/response.js into smaller files (Context reduction: file-size budgets and folder structure)
2. Add a deterministic boundary check (Deterministic architecture enforcement)
3. Add a dead-code and unused-dependency check (Code hygiene guards (dead code, unused dependencies, duplication, complexity))

## Scores by area

| Area | What it covers | Type | Score |
| --- | --- | --- | --- |
| Agent harness and worker briefs (guidance) | Written instructions and role briefs for AI agents. | guidance | 0/3 |
| Boundary policy recorded in ADRs | Written rules (ADRs: short decision records) for how the system's parts may depend on each other. | guidance | 0/3 |
| Deterministic architecture enforcement | An automatic check that fails when code breaks those rules. | enforcement | 0/3 |
| Proof the guard works (tests of the checks) | Tests proving the automatic checks really catch violations. | enforcement | 0/3 |
| Tests an agent can run and must pass | Automated tests an agent can run, and that CI runs. | enforcement | 3/3 |
| Linters, formatters and strict type checks | Linters (style and bug-pattern checkers), formatters and strict type checks. | enforcement | 3/3 |
| Pre-commit hooks and CI gates | Checks that run before a commit (hooks) and on every pull request (CI), and can't be skipped. | enforcement | 3/3 |
| Code hygiene guards (dead code, unused dependencies, duplication, complexity) | Checks that fail when unused code, unused packages, copies or overly complex code are added. | enforcement | 0/3 |
| Development environment setup files | Files that help start the app the same way on any machine. This audit never starts the app. | environment | 1/3 |
| Context reduction: file-size budgets and folder structure | Small files and a clear folder layout, so an agent reads less to make a change. | context | 1/3 |
| Specs, docs and ADRs that pin intent | README, decision records and templates that pin down intent. | guidance | 1/3 |
| Small-change and review discipline | Small commits linked to reviewed pull requests. | process | 3/3 |

15 of 36 points. Guidance never counts as enforcement.

## How this compares

- **expressjs/express (this report): 42/100**
- honojs/hono (public repo): 50/100
- Well-guarded fixture (synthetic fixture, measured): 100/100

_Public repos measured with this helper version on the commits shown; the well-guarded fixture is a synthetic repository in regression-fixtures/ built to follow the method, labelled as such._

## Possible committed secrets

None found by pattern. That is not proof there are none.


## Detailed findings for engineers

### Agent harness and worker briefs (guidance) (guidance): 0/3

- [ ] agent instruction files: none found (harness.instructions)
- [ ] subagent/role/brief files: none found (harness.roles)
- [ ] agent roles identified: none (harness.two_roles)
- [ ] instructions name check commands: False (harness.check_commands)

### Boundary policy recorded in ADRs (guidance): 0/3

- [ ] ADR files: 0  (policy.adrs)
- [ ] ADRs touching boundaries: none found (policy.boundary_adr)
- [ ] boundary topics in ADRs (ports, adapters, injection, direction, capabilities): none (policy.boundary_topics)
- Not measured: Whether the recorded boundary policy is sound (needs human review).

### Deterministic architecture enforcement (enforcement): 0/3

- [ ] boundary/architecture check configs, commands or scripts: none found (arch.check_exists)
- [ ] architecture check runs in CI: False (arch.in_ci)
- [ ] architecture check runs in a local or agent gate: False (arch.in_local_gate)
- [ ] contract test signals: none found (arch.contract_tests)
- Not measured: Whether public port types expose only permitted capabilities (needs design review).
- Not measured: Whether check settings and config files are protected from agent edits (e.g. CODEOWNERS helps but enforcement is not measured).
- Not measured: Whether missing config or a skipped required check fails rather than passes (only obvious '|| true' patterns are detected).

### Proof the guard works (tests of the checks) (enforcement): 0/3

- [ ] tests of the architecture checks: none found (proof.tests_of_checks)
- [ ] planted-violation fixtures: none found (proof.planted_violations)
- Not measured: File-name signals only. Whether each planted violation really fails its check is not measured (the audit does not run tests).

### Tests an agent can run and must pass (enforcement): 3/3

- [x] test files found: 92 (tests.files)
- [x] test command/config: {"package.json:scripts.test": "mocha --require test/support/env --reporter spec --check-leaks test/ test/acceptance/"} (tests.command)
- [x] CI files that run tests: .github/workflows/ci.yml, .github/workflows/legacy.yml (tests.ci)
- [x] test-to-source line ratio: 3.49 (tests.ratio)

> **Claude's explanation of the measured data:** The test command runs mocha and CI runs it on pull requests; the test-to-source line ratio is 3.49 (tests.test_to_source_line_ratio). Tests were not run: not measured.


### Linters, formatters and strict type checks (enforcement): 3/3

- [x] lint config/scripts: .eslintrc.yml, package.json scripts.lint: eslint ., package.json scripts.lint:fix: eslint . --fix (static.lint)
- [x] format config/scripts: .editorconfig (static.format)
- [x] CI runs lint: True (static.lint_in_ci)
- [ ] strict typing: None (static.strict_types)

### Pre-commit hooks and CI gates (enforcement): 3/3

- [x] CI config: .github/workflows/ci.yml, .github/workflows/codeql.yml, .github/workflows/legacy.yml, .github/workflows/npm-publish.yml, .github/workflows/scorecard.yml (gates.ci)
- [x] CI runs on pull requests: True (gates.ci_on_pr)
- [ ] git hooks: none found; agent hooks: none found (gates.hooks)
- [x] steps that don't fail the build (continue-on-error / allow_failure / || true): none (gates.no_soft_fail)
- Not measured: Whether branch protection requires CI to pass before merge (a GitHub/GitLab setting, not stored in the repo).

### Code hygiene guards (dead code, unused dependencies, duplication, complexity) (enforcement): 0/3

- [ ] hygiene tools configured: none found (hygiene.tool)
- [ ] hygiene tools in a pull-request CI gate that fails the build: none (hygiene.in_pr_ci)
- [ ] hygiene tools in a git or agent hook: none (hygiene.in_local_gate)
- [ ] categories gated (of dead code, unused dependencies, duplication, complexity): none (hygiene.two_categories)
- Not measured: not measured: knip counts (not run; pass --run-knip after the user allows it)

> **Claude's explanation of the measured data:** No dead-code, unused-dependency, duplication or complexity tool was found in CI or hooks (agent_constraints.code_hygiene.tools_configured is empty). The ESLint config has no complexity or max-lines rule set to error.


### Development environment setup files (environment): 1/3

- [ ] compose/Dockerfile/devcontainer: none found (env.container)
- [ ] Makefile/task runner/setup scripts: none found (env.runner)
- [ ] .env.example: none found (env.example)
- [x] seed data / setup docs / tool versions: README setup section (env.reproducible)
- Not measured: Presence only. Whether the environment actually starts is not measured (the audit never runs project code).

### Context reduction: file-size budgets and folder structure (context): 1/3

- [ ] median lines per product source file: 271 (context.median)
- [ ] share of files over 300 lines: 0.429 (3 files) (context.soft_budget)
- [ ] share of files over 500 lines: 0.429 (3 files) (context.hard_budget)
- [x] max folder depth: 5, folders: 68 (context.depth)

> **Claude's explanation of the measured data:** Three product files are over 500 lines, led by lib/response.js at 1,050 lines (method.context_size.largest_product_files). An agent editing responses has to read the whole file.


### Specs, docs and ADRs that pin intent (guidance): 1/3

- [x] README: {"path": "Readme.md", "lines": 282, "mentions_setup_or_install": true, "mentions_tests": true, "mentions_architecture": false} (specs.readme)
- [ ] ADR/architecture docs: none found (specs.adr)
- [ ] PR/issue templates: none found (specs.templates)
- [ ] docs dir/contributing: none (specs.docs)

### Small-change and review discipline (process): 3/3

- [x] median source lines changed per commit (generated files excluded): 6.0; raw including generated: 6.0 (review.median_size)
- [x] share of commits over 500 source lines (generated excluded): 0.012; raw including generated: 0.012 (review.large_commits)
- [x] share of commits linked to a pull request: 1.0 (review.pr_linked)
- [x] share of vague commit messages: 0.0 (review.messages)
- Not measured: Whether pull requests were actually reviewed and approved (not visible in git history).

> **Claude's spot-check (scores unchanged):** gates: The CI workflow runs lint and tests on pull requests; whether branch protection requires them to pass is a GitHub setting: not measured.

## Fix plan with ready-to-paste fixes

In order, enforcement first. Each fix comes from a fixed library keyed by check id, so it is the same every run.

### Week 1

#### Add a deterministic boundary check (arch.check_exists)

The agent can add imports across subsystem boundaries, or reach storage or production adapters indirectly, and nothing catches it. File: .dependency-cruiser.cjs

```js
// npm i -D dependency-cruiser   then add  "arch": "depcruise src --config .dependency-cruiser.cjs"  to package.json scripts
module.exports = {
  forbidden: [
    { name: "no-circular", severity: "error", from: {}, to: { circular: true } },
    { name: "core-does-not-import-adapters", severity: "error",
      from: { path: "^src/core" }, to: { path: "^src/(adapters|db|http|infra)" } },
    { name: "no-reaching-into-internals", severity: "error",
      from: {}, to: { path: "^src/[^/]+/internal/", pathNot: "^src/([^/]+)/" } },
  ],
  options: { doNotFollow: { path: "node_modules" }, tsConfig: { fileName: "tsconfig.json" } },
};
```

#### Add a dead-code and unused-dependency check (hygiene.tool)

No dead-code, unused-dependency, duplication or complexity tool is set up, so an agent can leave unused code and copies behind and nothing notices. File: knip.json

```json
{
  "$schema": "https://unpkg.com/knip@5/schema.json",
  "entry": ["src/index.ts"],
  "project": ["src/**/*.ts"]
}
// npm i -D knip   then add  "knip": "knip"  to package.json scripts
```

#### Run the boundary check on every pull request (arch.in_ci)

No architecture check runs in CI, so boundary breaks can merge if reviewers miss them. File: .github/workflows/ci.yml

```yaml
      - run: npm run arch
```

### Week 2

#### Give the agent the boundary check before it finishes (arch.in_local_gate)

No local or agent gate runs the architecture check, so the agent doesn't get fast boundary feedback. File: .claude/settings.json

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "npm run arch >&2 || exit 2" } ] }
    ]
  }
}
```

#### One contract test suite for the real and the fake adapter (arch.contract_tests)

No contract tests were found, so a fake adapter can drift from the real one without anything catching it. File: test/contracts/storage.contract.ts

```ts
import { describe, expect, it } from "vitest";

export function storageContract(name: string, make: () => Promise<Storage>) {
  describe(name + " meets the Storage contract", () => {
    it("returns what was saved", async () => {
      const s = await make();
      await s.put("k", "v");
      expect(await s.get("k")).toBe("v");
    });
    it("returns undefined for a missing key", async () => {
      expect(await (await make()).get("missing")).toBeUndefined();
    });
  });
}
// storage.fake.test.ts:  storageContract("FakeStorage", async () => new FakeStorage());
// storage.real.test.ts:  storageContract("SqlStorage", async () => new SqlStorage(testDb()));
```

#### Test that the boundary check fails when it should (proof.tests_of_checks)

Nothing tests the checks themselves, so a guard that silently stopped working would go unnoticed. File: test/arch-check.test.ts

```ts
import { execFileSync } from "node:child_process";
import { expect, it } from "vitest";

it("boundary check fails on a planted forbidden import", () => {
  expect(() =>
    execFileSync("npx", ["depcruise", "test/fixtures/arch-violation", "--config", ".dependency-cruiser.cjs"], { stdio: "pipe" }),
  ).toThrow();
});
```

### Week 3

#### Plant a violation the check must catch (proof.planted_violations)

No planted violations were found, so there is no evidence the guard fails on a forbidden import, a re-export bypass or a fake that breaks its contract. File: test/fixtures/arch-violation/src/core/order.ts

```ts
// Planted violation: core imports an adapter directly. The boundary check must fail on this file.
import { db } from "../adapters/db";

export const loadOrder = (id: string) => db.query("select * from orders where id = $1", [id]);
```

#### Fail pull requests that add dead code or unused packages (hygiene.in_pr_ci)

No hygiene check fails a pull request, so dead code, unused packages or overly complex functions from an agent can merge. File: .github/workflows/ci.yml

```yaml
      - run: npx knip
```

#### Run the hygiene check before the agent finishes (hygiene.in_local_gate)

No local or agent hook runs a hygiene check, so the agent gets no fast feedback before it finishes. File: .husky/pre-push

```bash
npm run knip
```

### Week 4 and later

#### Also cap complexity and duplication (hygiene.two_categories)

Fewer than two kinds of hygiene problem are gated, so the others can grow with every agent change. File: eslint.config.mjs (add to the config array) and .jscpd.json

```js
{
  rules: {
    complexity: ["error", 15],
    "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }],
    "max-depth": ["error", 4],
  },
},
// .jscpd.json  (run: npx jscpd src)
// { "threshold": 3, "reporters": ["console"], "ignore": ["**/dist/**", "**/*.test.*"] }
```

#### Turn on strict type checking (static.strict_types)

Type checking is missing or not strict, so type errors from agent edits may slip through. File: tsconfig.json

```json
{
  "compilerOptions": { "strict": true, "noUncheckedIndexedAccess": true, "noImplicitOverride": true }
}
// add  "typecheck": "tsc --noEmit"  to package.json scripts and run it in CI
```

#### Check changes locally and when the agent finishes (gates.hooks)

Nothing checks the agent's changes locally before they are committed or before the agent finishes. File: .claude/settings.json (agent hook) and .husky/pre-commit (git hook)

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "npm run check >&2 || exit 2" } ] }
    ]
  }
}

# npm i -D husky && npx husky init, then put this in .husky/pre-commit
npm run lint
npm run typecheck
npm test -- --run
```

#### Add a devcontainer (and compose for services) (env.container)

No container or devcontainer setup, so an agent (or a new engineer) may not be able to start the app the same way every time. File: .devcontainer/devcontainer.json

```json
{
  "name": "app",
  "image": "mcr.microsoft.com/devcontainers/typescript-node:20",
  "postCreateCommand": "npm ci",
  "forwardPorts": [3000]
}
```

#### One command to set up, run and check (env.runner)

No Makefile, task runner or setup script gives one command to set up or start the app. File: Makefile

```makefile
setup:
	npm ci
dev:
	npm run dev
check:
	npm run lint && npm run typecheck && npm test
```

#### Document configuration in .env.example (env.example)

No .env.example, so required configuration is undocumented and hard to reproduce. File: .env.example

```bash
# Copy to .env and fill in. Never commit .env.
DATABASE_URL=postgres://postgres:dev@localhost:5432/app
PORT=3000
# Ask Claude: "List every environment variable this code reads (process.env, os.environ, os.Getenv)
# and add each one here with a placeholder and a one-line comment."
```

#### Add agent instructions (harness.instructions)

The agent gets no repo-specific instructions, so it guesses the commands, conventions and limits. File: CLAUDE.md (and the same text in AGENTS.md)

```markdown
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
```

#### Give the reviewer role a written brief (harness.roles)

There are no per-role briefs or subagent definitions, so each agent role has no written job description. File: .claude/agents/reviewer.md

```markdown
---
name: reviewer
description: Reviews a change against the spec and the boundaries in CLAUDE.md
tools: Read, Grep, Glob, Bash
---
You review diffs. Check boundaries, missing tests and unverified claims.
Run npm run check before you report. Report only concrete findings with file and line.
```

#### Separate planning from building (harness.two_roles)

Fewer than two distinct agent roles are defined, so responsibilities like planning, building and reviewing aren't separated in writing. File: .claude/agents/planner.md

```markdown
---
name: planner
description: Turns a request into small, testable steps
tools: Read, Grep, Glob, Bash
---
You plan. Split work into steps under 300 lines, each with the test that proves it.
Run npm run check before you report. Report only concrete findings with file and line.
```

#### Name the check commands in the instructions (harness.check_commands)

The instructions don't name the commands the agent should run to check its work. File: CLAUDE.md (add)

```markdown
## Before you say you're done
Run npm run check (lint, types, tests, boundary check). If anything fails, fix it or say exactly what fails.
```

#### Record your first decisions as ADRs (policy.adrs)

Architecture decisions aren't recorded, so the agent can undo them without knowing. File: docs/adr/0001-record-architecture-decisions.md

```markdown
# ADR 0001: Record architecture decisions

Date: YYYY-MM-DD. Status: accepted.

## Context
Decisions are made in chat and lost.

## Decision
We record significant decisions as numbered ADRs in docs/adr.

## Consequences
What gets easier, what gets harder, and which automated check enforces this.
```

#### Write down the boundary policy (policy.boundary_adr)

No ADR records the boundary policy, so nothing written tells the agent which dependency directions are allowed. File: docs/adr/0002-module-boundaries.md

```markdown
# ADR 0001: Module boundaries

Date: YYYY-MM-DD. Status: accepted.

## Context
Agents and engineers wire modules together in ad-hoc ways.

## Decision
Core logic depends only on ports it owns. Adapters implement ports and are injected at startup. Allowed directions: api -> core -> ports; adapters -> ports. Existing exceptions stay until migrated; migrated modules cannot regress.

## Consequences
What gets easier, what gets harder, and which automated check enforces this.
```

#### Ask Claude to draft the boundary rules (policy.boundary_topics)

No ADR describes ports, adapters, dependency injection or permitted dependency directions. File: Claude prompt

```
Read the import graph of src/. Draft an ADR that names each subsystem, its public entry point, the ports it owns,
and the dependency directions that are allowed. List the current violations separately as migration items.
```

#### Start recording architecture decisions (specs.adr)

Architecture decisions aren't recorded, so the agent can undo them without knowing. File: docs/adr/0001-record-architecture-decisions.md

```markdown
# ADR 0001: Record architecture decisions

Date: YYYY-MM-DD. Status: accepted.

## Context
Decisions are made in chat and lost.

## Decision
We record significant decisions as numbered ADRs in docs/adr.

## Consequences
What gets easier, what gets harder, and which automated check enforces this.
```

#### Add a pull request template (specs.templates)

No PR or issue template pins down what a change must do and how it is verified. File: .github/pull_request_template.md

```markdown
## What changed and why

## How it was verified
- [ ] Tests added or updated
- [ ] npm run check passes locally

## Risk
What could break, and how we would notice.
```

#### Add a CONTRIBUTING guide (specs.docs)

Little supporting documentation for how the system fits together. File: CONTRIBUTING.md

```markdown
# Contributing
1. Set up: make setup
2. Make a small change on a branch (aim for under 300 lines).
3. Run make check. It must pass.
4. Open a pull request using the template.
```

#### Split long files behind their tests (context.median)

Typical files are long, so the agent has to read more context for each change. File: Claude prompt

```
Take the largest file in hotspots.largest_source_files from /tmp/ai-readiness-stats.json. Without changing behaviour,
split it into smaller modules of under 300 lines each, grouped by responsibility. Run the tests after each step.
```

#### Add a file-size budget check (context.soft_budget)

Many files exceed the 300-line soft budget, which makes the agent's working context larger. File: scripts/size-budget.sh (run it in CI and the pre-commit hook)

```bash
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
```

#### Fail the build above 500 lines (ESLint) (context.hard_budget)

Some files exceed the 500-line hard budget, so a single file can crowd the agent's context. File: eslint.config.mjs

```js
{ rules: { "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }] } },
```

> **Claude's suggestion:** Start with the boundary check and the hygiene check in the fix plan: both are one config file plus one CI step, and they turn rules reviewers already apply into checks an agent can't skip.

## Not measured

- File-name signals only. Whether each planted violation really fails its check is not measured (the audit does not run tests).
- Presence only. Whether the environment actually starts is not measured (the audit never runs project code).
- Where pull request time goes: no pull request history was given.
- Whether branch protection requires CI to pass before merge (a GitHub/GitLab setting, not stored in the repo).
- Whether check settings and config files are protected from agent edits (e.g. CODEOWNERS helps but enforcement is not measured).
- Whether missing config or a skipped required check fails rather than passes (only obvious '|| true' patterns are detected).
- Whether public port types expose only permitted capabilities (needs design review).
- Whether pull requests were actually reviewed and approved (not visible in git history).
- Whether the recorded boundary policy is sound (needs human review).
- not measured: knip counts (not run; pass --run-knip after the user allows it)

---

Want a second opinion? Send me your report and I'll do a free 15-minute review: [bisongventures.com](https://bisongventures.com) or [LinkedIn](https://www.linkedin.com/in/ebanbisong/).
