<div align="center">

<img src="assets/banner.svg" alt="AI Readiness Audit: Is your codebase ready for AI coding agents to ship fast without breaking things? A Claude Code skill by Bisong Ventures" width="100%">

<br>

[![License: MIT](https://img.shields.io/badge/license-MIT-5980e6.svg)](LICENSE) [![Version 3.1.0](https://img.shields.io/badge/version-3.1.0-13243b.svg)](ai-readiness-audit/SKILL.md) [![Claude Code skill](https://img.shields.io/badge/Claude%20Code-skill-13243b.svg)](https://code.claude.com/docs/en/skills) [![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-13243b.svg)](ai-readiness-audit/scripts/collect_stats.py)

**A free Claude Code skill that checks whether your codebase is set up for AI coding agents to ship fast without things breaking.**

[Install](#quick-start) &nbsp;&middot;&nbsp; [How it works](#how-it-works) &nbsp;&middot;&nbsp; [What it checks](#what-it-checks) &nbsp;&middot;&nbsp; [Sample report](examples/sample-report.md) &nbsp;&middot;&nbsp; [bisongventures.com](https://bisongventures.com)

</div>

---

## Why this exists

Your team uses AI coding agents to write more code, faster. But speed only helps if something catches the mistakes.

Instructions such as `CLAUDE.md`, `AGENTS.md` and rules files **guide** an agent. They never **enforce** anything. An agent can read "don't import across module boundaries" and still do it, and nothing stops the change unless a check fails.

Deterministic checks are the straitjacket. Architecture checks, tests, lint, type checks, hooks and CI gates run the same way every time, whether a person or an agent made the change. If a rule matters, a machine should check it.

This audit measures how well your repository does that. It scores guidance and enforcement separately, and it never counts an instruction file as a check.

## What it checks

### Three headline questions

Each is answered **yes**, **partial** or **no**, with the evidence behind the answer.

| # | Question | What a "yes" looks like |
| --- | --- | --- |
| 1 | **Agent harness:** do agents get clear rules, roles and a way to check their own work? | Agent instruction files exist, role files, briefs or subagent definitions exist, and the instructions name the check commands or say checks must pass. |
| 2 | **Reproducible environment:** can the application be started in a known setup? | At least 3 of these 4: a container setup, a Makefile or setup script, a `.env.example`, and seed data, setup notes or pinned tool versions. |
| 3 | **CI enforcement:** do the checks run on every change? | CI configuration exists. The report also says whether CI runs on pull requests. Whether CI must pass before merge is a hosting setting, so it is reported as "not measured". |

### Eleven scored areas

Each area is scored from 0 to 3 by fixed checks. The overall score is out of 100, with a letter grade from A to F.

| Area | Type | What earns points |
| --- | --- | --- |
| Agent harness and worker briefs | Guidance | Instruction files, role or brief files, at least two roles, and instructions that name check commands |
| Boundary policy recorded in ADRs | Guidance | ADR files that record boundaries, ports and adapters, or allowed dependency directions |
| Deterministic architecture enforcement | Enforcement | Boundary or architecture checks (including custom ones traced through CI and hooks) that run on pull requests or in a local or agent gate; contract tests |
| Proof the guard works | Enforcement | Tests of the architecture checks themselves, and planted-violation fixtures |
| Tests an agent can run and must pass | Enforcement | Test files, a test command, tests in CI, and a healthy test-to-source ratio |
| Linters, formatters and strict type checks | Enforcement | Lint and formatter setup, lint in CI, strict typing |
| Pre-commit hooks and CI gates | Enforcement | CI on pull requests, git or agent hooks, and no gate step that is allowed to fail |
| Runnable development environment | Environment | The four signals from headline question 2 |
| Context reduction: file-size budgets and folder structure | Context | Small median file size, few files over 300 or 500 lines, limited folder depth |
| Specs, docs and ADRs that pin intent | Guidance | A substantial README, architecture docs or ADRs, PR or issue templates, contributing guide |
| Small-change and review discipline | Process | Small commits, few very large commits, commits linked to pull requests, clear commit messages |

**Enforcement score.** A separate score out of 100, calculated from the enforcement areas only. It shows how much of an agent's output is actually checked by machines.

Generated files and build output are excluded from file-size and commit-size stats. Anything the script can't determine is reported as **"not measured"** rather than guessed. The full rules and thresholds are in [rubric.md](ai-readiness-audit/rubric.md), and the engineering principles behind each check (Fowler; Ford, Parsons and Kua; Richards and Ford; Böckeler) are in [principles.md](ai-readiness-audit/principles.md).

## Quick start

**Requirements:** [Claude Code](https://code.claude.com) and Python 3.8 or later (standard library only, nothing to install). Git is optional; without it, history-based checks are marked "not measured".

```bash
git clone https://github.com/ebisong/ai-readiness-audit.git
mkdir -p ~/.claude/skills
cp -r ai-readiness-audit/ai-readiness-audit ~/.claude/skills/
```

Then open Claude Code in the repository you want to audit and run:

```
/ai-readiness-audit
```

The skill writes `ai-readiness-report.md` in the repository root. To install it for one project only, copy the folder into `<repo>/.claude/skills/` instead. To use it in the Claude app, see [INSTALL.md](INSTALL.md).

> **Read-only.** The audit only reads files and git history. It never edits, commits or pushes your code, never installs packages, never runs your application, and never sends data anywhere. The only file it writes is the report.

## Sample report

From the [sample report](examples/sample-report.md), produced from the public repository [expressjs/express](https://github.com/expressjs/express). It is a sample, not a client result.

```markdown
### The three headline checks

| Question | Answer |
| --- | --- |
| Do you have an agent system or harness where each agent knows its job and can check its own work? | No |
| Can you spin up the application in an environment? | Partial |
| Do you have CI? | Partial |

### Score

- Overall: 45/100 (grade D), from 15/33 points.
- Enforcement score: 60/100. Tests, lint and CI are solid; architecture-level checks are missing.

### Top 3 risks (in business terms)

1. An agent has no written brief. ... Mistakes are caught later, by people, which slows shipping.
2. Nothing checks architecture boundaries. ... an agent can add imports across module boundaries
   without anything catching it until a bug shows up.
3. The riskiest files are large. lib/response.js is 1,050 lines, changed 45 times ...
```

The full report has an executive summary for leadership, detailed findings for engineers with evidence cited to the script's JSON, and a 30-day plan.

## How it works

```mermaid
flowchart LR
    A[Your repository] --> B["collect_stats.py<br/>measures and scores"]
    B --> C[JSON with measurements,<br/>scores and evidence]
    C --> D["Claude explains the results,<br/>citing the JSON"]
    D --> E[ai-readiness-report.md]
```

1. **The script measures and scores.** `scripts/collect_stats.py` reads the repository and git history and computes every measurement, score, grade and headline answer. The output is deterministic: the same repository state always gives the same JSON.
2. **Claude explains.** Claude reads the JSON, spot-checks the files it points to, and writes the report in plain English. It does not compute or change any score.
3. **Every claim is cited.** Findings cite the JSON field they come from. If the script could not measure something, the report says "not measured".

## What you get

- **Executive summary (one page):** the three headline answers, the overall score and grade, the enforcement score, the top 3 risks and the top 3 quick wins.
- **Detailed findings:** each area with its score, evidence, gaps and the principle behind it, plus hotspots, possible committed secrets (file paths and line numbers only) and a "not measured" list.
- **30-day plan:** week by week, putting deterministic checks before more instructions.

## Repo layout

```
.
├── README.md
├── INSTALL.md                      # Install for Claude Code or the Claude app
├── LICENSE                         # MIT
├── assets/
│   └── banner.svg
├── examples/
│   └── sample-report.md            # Sample report from a public repository
├── ai-readiness-audit/             # The skill itself; copy this folder into ~/.claude/skills/
│   ├── SKILL.md
│   ├── INSTALL.md
│   ├── rubric.md                   # Scoring rules, thresholds and headline rules
│   ├── principles.md               # Engineering principles behind each check
│   ├── report-template.md          # Report structure
│   ├── examples/sample-report.md
│   └── scripts/collect_stats.py    # Read-only script that measures and scores
└── regression-fixtures/            # Small repos used to test the scoring script
```

## Contributing

Found a wrong score or a check that was missed? Please [open an issue](https://github.com/ebisong/ai-readiness-audit/issues) with the repository (if public), the commit, and the part of the report that looks wrong. Pull requests are welcome; please include a fixture in `regression-fixtures/` that shows the fix.

## Need help acting on the results?

The audit tells you where an agent can currently break things without anything catching it. Fixing that is a question of which checks to add, in what order, and how the team works with agents day to day.

I help small software teams ship faster with AI without things breaking, and without hiring a full-time CTO. I'm a former VP of Engineering, and I start with a fixed-price audit, then stay on as a monthly advisor if it helps.

**[bisongventures.com](https://bisongventures.com)**

## License

[MIT](LICENSE) &copy; 2026 Eban Bisong / Bisong Ventures
