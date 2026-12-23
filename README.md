<div align="center">

<img src="assets/banner.svg" alt="AI Readiness Audit: Is your codebase ready for AI coding agents to ship fast without breaking things? A Claude Code skill by Bisong Ventures" width="100%">

<br>

[![License: MIT](https://img.shields.io/badge/license-MIT-5980e6.svg)](LICENSE) [![Version 4.2.0](https://img.shields.io/badge/version-4.2.0-13243b.svg)](ai-readiness-audit/SKILL.md) [![Self-audit 94/100 A](https://img.shields.io/badge/self--audit-94%2F100%20A-5980e6.svg)](#we-run-it-on-ourselves) [![CI](https://github.com/ebisong/ai-readiness-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/ebisong/ai-readiness-audit/actions/workflows/ci.yml) [![Claude Code skill](https://img.shields.io/badge/Claude%20Code-skill-13243b.svg)](https://code.claude.com/docs/en/skills) [![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-13243b.svg)](ai-readiness-audit/scripts/collect_stats.py)

**Using AI every day, yet shipping hasn't sped up? This free repo check (runs as a Claude Code skill) pinpoints where missing tests, review gates, and CI checks are slowing AI-assisted work down.**

**Runs entirely on your machine. No code leaves it.**

[Install](#quick-start) &nbsp;&middot;&nbsp; [CEO or CTO?](#how-a-ceo-uses-it) &nbsp;&middot;&nbsp; [What it checks](#what-it-checks) &nbsp;&middot;&nbsp; [Sample report](examples/sample-report.md) &nbsp;&middot;&nbsp; [bisongventures.com](https://bisongventures.com)

</div>

---

<p align="center"><a href="examples/sample-report.html"><img src="assets/report-preview.png" alt="Preview of the HTML report: score dial, three headline questions in red, amber or green, and the top 3 risks" width="80%"></a></p>
<p align="center"><sub>The HTML report for the public expressjs/express repository (a sample, not a client result).</sub></p>

## Why this exists

Your team uses AI coding agents to write more code, faster, yet shipping hasn't sped up. Code review and testing turn into the bottleneck. Speed only helps when automatic checks catch mistakes before a human has to.

Instructions such as `CLAUDE.md`, `AGENTS.md` and rules files **guide** an agent. They never **enforce** anything. An agent can read "don't import across module boundaries" and still do it, and nothing stops the change unless a check fails.

Deterministic checks are the straitjacket. Architecture checks, tests, lint, type checks, hygiene checks, hooks and CI gates run the same way every time, whether a person or an agent made the change. If a rule matters, a machine should check it.

This audit measures how well your repository does that. It scores guidance and enforcement separately, and it never counts an instruction file as a check.

## How a CEO uses it

You don't need to run anything yourself. Ask an engineer to run the audit (about 10 minutes) and send you `ai-readiness-report.html`. The first page is written for you:

- one score and grade, plus an **enforcement score**: how much of the AI's work is checked by machines rather than people
- three questions answered in red, amber or green: do your AI agents know their job, are the setup files there to start the app the same way on any machine (the audit doesn't start it), and do automatic checks run on every change
- the top 3 risks, starting with problems found in your code, each with what it means for **shipping speed** and for **things breaking**

Use **Print / save as PDF** to take it into a board or planning meeting.

## How a CTO uses it

Run it yourself in about 10 minutes. Then work through the **fix plan**: every failed check comes with a ready-to-paste fix (a CI step, a Knip or ESLint config, a dependency-cruiser or import-linter rule, a `.env.example`, a devcontainer, or a prompt to give Claude), grouped into weeks with deterministic checks first. Every score cites the measured evidence, so you can argue with a specific check rather than an opinion. Re-run it after each fix and watch the enforcement score move.

## What it checks

### What is slowing you down

Code can get written in minutes and still take a week to ship. If you say yes, the audit asks GitHub for the times and sizes of up to 30 recent merged pull requests, then shows where they sat. You get the biggest hold-up and one fix to start with.

| Where the time goes | The fix you get |
| --- | --- |
| Waiting for a person to review | Turn the mechanical review comments into checks, so people review what needs judgment |
| Code changing after the pull request opened | One fast command agents run before they open it |
| The same, and small changes touch many files | Give the most tangled part one way in, with a check that enforces it |
| Waiting for automatic checks | Run only the tests a change affects, and the full set after merge |
| Finished, waiting for someone to merge | Merge automatically once the required checks pass |

It reads no code, titles, comments or people's names, and it never changes your score. It can't see the time before a pull request opens. It needs a GitHub repo with at least 10 merged pull requests and the [GitHub CLI](https://cli.github.com).

### Three headline questions

Each is answered **yes**, **partial**, **not tested** or **no**, with the evidence behind the answer.

| # | Question | What a "yes" looks like |
| --- | --- | --- |
| 1 | **Agent harness:** do agents get clear rules, roles and a way to check their own work? | Tests exist, agent instruction files exist, role files, briefs or subagent definitions exist, and the instructions name the check commands or say checks must pass. |
| 2 | **Reproducible environment:** can the application be started in a known setup? | Never a "yes", because the audit doesn't start the app. It says "not tested" when it finds at least 3 of these 4: a container setup, a Makefile or setup script, a `.env.example`, and seed data, setup notes or pinned tool versions. |
| 3 | **CI enforcement:** do the checks run on every change? | CI configuration exists and runs on pull requests. Whether CI must pass before merge is a hosting setting, so it is reported as "not measured". |

### Twelve scored areas

Each area is scored from 0 to 3 by fixed checks and all areas count equally. The overall score is out of 100, with a letter grade from A to F. A repository with no automated tests can't get a grade above D.

| Area | Type | What earns points |
| --- | --- | --- |
| Agent harness and worker briefs | Guidance | Instruction files, role or brief files, at least two roles, and instructions that name check commands |
| Boundary policy recorded in ADRs | Guidance | ADR files that record boundaries, ports and adapters, or allowed dependency directions |
| Deterministic architecture enforcement | Enforcement | Boundary or architecture checks (including custom ones traced through CI and hooks) that run on pull requests or in a local or agent gate; contract tests |
| Proof the guard works | Enforcement | Tests of the architecture checks themselves, and planted-violation fixtures |
| Tests an agent can run and must pass | Enforcement | Test files, a test command, tests in CI, and a healthy test-to-source ratio |
| Linters, formatters and strict type checks | Enforcement | Lint and formatter setup, lint in CI, strict typing |
| **Code hygiene guards** (new in 4.0) | Enforcement | Dead-code, unused-dependency, duplication or complexity checks (knip, vulture, jscpd, deptry, ESLint complexity rules and more) that fail the build in pull-request CI or a hook |
| Pre-commit hooks and CI gates | Enforcement | CI on pull requests, git or agent hooks, and no gate step that is allowed to fail |
| Development environment setup files | Environment | The four signals from headline question 2 |
| Context reduction: file-size budgets and folder structure | Context | Small median file size, few files over 300 or 500 lines, limited folder depth |
| Specs, docs and ADRs that pin intent | Guidance | A substantial README, architecture docs or ADRs, PR or issue templates, contributing guide |
| Small-change and review discipline | Process | Small commits, few very large commits, commits linked to pull requests, clear commit messages |

**Code hygiene guards.** Coding agents write fast and rarely delete. The question isn't whether dead code exists today; it's whether anything **stops an agent adding more**. A tool only counts when it runs in a gate that fails the build; a step marked `continue-on-error` or `|| true` is listed but not counted. For JavaScript and TypeScript repos you can optionally let the skill run knip (only if it's already installed; it asks first and never downloads anything). That count is shown for information and never changes the score.

**Enforcement score.** A separate score out of 100, calculated from the enforcement areas only.

Generated files and build output are excluded from file-size and commit-size stats. Anything the script can't determine is reported as **"not measured"** rather than guessed. The full rules are in [rubric.md](ai-readiness-audit/rubric.md), and the engineering principles behind each check (Fowler; Ford, Parsons and Kua; Richards and Ford; Böckeler) are in [principles.md](ai-readiness-audit/principles.md).

## How it compares

Measured with helper 4.2.0. Re-run them yourself with `python3 tools/update_benchmarks.py`.

| Repository | Score | Enforcement | Notes |
| --- | --- | --- | --- |
| [expressjs/express](https://github.com/expressjs/express) | 42/100 (D) | 50/100 | Strong tests, lint and CI; no agent instructions, architecture or hygiene checks |
| [honojs/hono](https://github.com/honojs/hono) | 50/100 (D) | 50/100 | Strong tests, lint, CI and docs; no agent instructions, architecture or hygiene checks |
| Well-guarded fixture | 100/100 (A) | 100/100 | A synthetic repository built to follow the method, measured the same way |
| This repository | 94/100 (A) | 100/100 | [We run it on ourselves](#we-run-it-on-ourselves) |

## Quick start

**Requirements:** [Claude Code](https://code.claude.com) and Python 3.8 or later (standard library only, nothing to install). Git is optional; without it, history-based checks are marked "not measured".

```bash
git clone https://github.com/ebisong/ai-readiness-audit.git
mkdir -p ~/.claude/skills
cp -r ai-readiness-audit/ai-readiness-audit ~/.claude/skills/
```

Or download `ai-readiness-audit.zip` from the [latest release](https://github.com/ebisong/ai-readiness-audit/releases/latest). Then open Claude Code in the repository you want to audit and run:

```
/ai-readiness-audit
```

The skill writes `ai-readiness-report.html` and `ai-readiness-report.md` in the repository root and opens the HTML report. To install it for one project only, copy the folder into `<repo>/.claude/skills/` instead. To use it in the Claude app, see [INSTALL.md](INSTALL.md).

> **Runs entirely on your machine. No code leaves it.** The audit only reads files and git history. It never edits, commits or pushes your code, never installs packages, and never runs your application. It leaves your machine for one thing only, and only if you say yes: asking GitHub for the times and sizes of up to 30 recent merged pull requests. The only files it writes are the two reports.

## How it works

```mermaid
flowchart LR
    A[Your repository] --> B["collect_stats.py<br/>measures and scores"]
    B --> C[JSON with measurements,<br/>scores, risks and fix plan]
    C --> D["Claude explains the results,<br/>citing the JSON"]
    D --> E["render_report.py<br/>HTML + Markdown"]
```

1. **The script measures and scores.** `scripts/collect_stats.py` reads the repository and git history and computes every measurement, score, grade, headline answer, top risk and fix. The same repository state always gives the same JSON.
2. **Claude explains.** Claude reads the JSON, spot-checks the files it points to, and writes short notes that cite the JSON. It does not compute or change any score.
3. **The renderer builds both reports.** `scripts/render_report.py` turns the JSON and the notes into a self-contained HTML file and a Markdown file. Claude's notes are labelled as such.

## What you get

- **One-page summary** for leadership: score, enforcement score, three headline answers in red, amber or green, the top 3 risks and what each means for shipping speed and breakage.
- **What is slowing you down**, if you allow the pull request timing: where changes wait and the one fix to start with.
- **Scores by area** for all 12 areas.
- **Fix plan** with a ready-to-paste fix for every failed check, grouped into weeks.
- **Comparison** with express, hono and the well-guarded fixture.
- **Detailed findings** with evidence, possible committed secrets (paths and line numbers only, found by pattern) and a "not measured" list.

## We run it on ourselves

This repository follows its own standards, and CI checks it on every push and pull request: ruff lint and format, a dead-code check (vulture), an import-boundary check between the measure, score and report layers (with planted-violation fixtures that prove it fails), a file-size budget (300 lines soft, 500 hard), a wiring check that the hooks and CI really call the gate, and the unit and regression tests. One command runs all of it, locally, in the pre-commit hook, in the Claude Code stop hook and in CI:

```bash
make setup   # once: installs ruff and vulture, enables the git hook
make check
make selfaudit
```

The self-audit scores **94/100 (A)** with an enforcement score of **100/100**. The points we lose are real: most commits in this history are large (the 4.0.0 rebuild landed as a few big commits rather than small reviewed pull requests), and none are linked to pull requests, so change and review discipline scores 1 of 3. We didn't tune the scorer to hide them.

## Repo layout

```
.
├── ai-readiness-audit/         # The skill; copy this folder into ~/.claude/skills/
│   ├── SKILL.md
│   ├── rubric.md, principles.md, report-template.md, INSTALL.md
│   ├── benchmarks.json         # Comparison numbers from real runs
│   ├── examples/sample-report.md
│   └── scripts/
│       ├── collect_stats.py    # Measures and scores (read-only)
│       ├── render_report.py    # Builds the HTML and Markdown reports
│       └── aira/               # measure / score / report modules
├── examples/                   # Sample HTML and Markdown report from a public repository
├── regression-fixtures/        # Fixture specs; repos and git history are built at test time
├── tests/                      # Unit, regression, rendering and guard tests
├── tools/                      # The repo's own gates (boundaries, size budget, wiring, benchmarks)
├── docs/adr/                   # Architecture decisions
├── scripts/check.sh            # The single gate: CI, pre-commit and Claude Code all call it
└── AGENTS.md, CLAUDE.md, CONTRIBUTING.md, INSTALL.md
```

## Contributing

Found a wrong score or a check that was missed? Please [open an issue](https://github.com/ebisong/ai-readiness-audit/issues) with the repository (if public), the commit, and the part of the report that looks wrong. Pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Please add a fixture spec in `regression-fixtures/` that shows the fix.

## Want a second opinion?

Send me your report and I'll do a free 15-minute review. I help small software teams ship faster with AI without things breaking, and without hiring a full-time CTO. I'm a former VP of Engineering; I start with a fixed-price audit, then stay on as a monthly advisor if it helps.

**[Book a 15-minute foundation call](https://book.bisongventures.com)** &nbsp;&middot;&nbsp; **[bisongventures.com](https://bisongventures.com)** &nbsp;&middot;&nbsp; **[LinkedIn](https://www.linkedin.com/in/ebanbisong/)**

## License

[MIT](LICENSE) &copy; 2026 Eban Bisong / Bisong Ventures
