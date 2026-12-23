---
name: ai-readiness-audit
description: Checks how ready a software team's codebase is for AI coding agents. A bundled read-only script measures and scores whether deterministic automated checks constrain and verify an agent's work (architecture checks, tests, types, lint, code hygiene guards, hooks, CI gates), plus agent instructions, ADRs, environment setup and file-size budgets. It produces a self-contained ai-readiness-report.html with a one-page CEO summary and a fix plan with ready-to-paste fixes, plus ai-readiness-report.md for engineers and agents. Use when someone asks for an AI-readiness audit, an agent-readiness or harness check, or wants to know whether AI coding agents can safely work in a repo.
license: MIT
---

# AI-readiness audit for AI coding agents

**Read-only promise.** This audit only reads files and git history. It never edits, commits or pushes code, never installs packages, never runs the application, and never sends your code anywhere. The one network request, pull request timing from GitHub, runs only if the user says yes. It writes two files in the repository root, `ai-readiness-report.html` and `ai-readiness-report.md`, plus scratch files in /tmp. Say this to the user before you start: **"Runs entirely on your machine. No code leaves it."**

## The question this audit answers

How well does this repository constrain and verify an AI coding agent's work with deterministic, automated checks, rather than leaving it to human judgment? Instructions (CLAUDE.md, AGENTS.md, briefs) guide an agent but enforce nothing, so guidance and enforcement are scored separately and an instruction file never counts as a check.

## Rules you must follow

1. **The scripts measure and score. You explain.** Every score, grade, headline answer, top risk and fix comes from `scripts/collect_stats.py`. Never compute, adjust or override them.
2. **Do not invent findings.** Every claim you write must come from the JSON or from a file you opened. Cite the JSON field, for example `(scores.areas[tests])`.
3. **Say "not measured" instead of guessing.** If the JSON lists something under `not_measured`, or a value is missing, write "not measured".
4. **Stay read-only.** Only read files and run read-only git commands. No installs, builds, formatters with write flags, commits or pushes. No network calls, except the pull request timing query in step 1 after the user says yes.
5. **Secrets:** report file paths and line numbers only. Never open, print or copy a suspected secret value.
6. **Wording:** plain English for a CEO first, then detail for engineers. Gloss any technical term the first time (for example "CI (checks that run on every change)"). Describe the team's situation, never label the reader's background.

## Steps

### 1. Tell the user what will happen
One or two sentences: read-only, two report files written, no code leaves the machine. The only network request is the optional one below.

**Optional knip run (JavaScript/TypeScript repos only).** If the repo has a `package.json`, ask: "May I run knip, if it is already installed in this repo, to count unused files and dependencies? It installs nothing and uses no network." Only if the user says yes, add `--run-knip` in step 2. Otherwise the report says "not measured" for those counts.

**Optional pull request timing (GitHub repos only).** If `gh` is installed (`command -v gh`) and `git remote -v` shows GitHub, ask the question below. Don't run any other `gh` command before the answer, because even `gh auth status` contacts GitHub. Ask: "May I ask GitHub for the times and sizes of up to 30 recent merged pull requests? It shows where changes get stuck. It reads no code, titles, comments or people's names, and changes nothing." Only if the user says yes, run this from the repository root, then add `--pr-history /tmp/ai-readiness-prs.json` in step 2:

```
gh api graphql -F owner='{owner}' -F repo='{repo}' -F query=@"${CLAUDE_SKILL_DIR}/scripts/pr_timing.graphql" > /tmp/ai-readiness-prs.json
```

If GitHub answers with a 502, run it once more with `-F count=15` added. If it still fails, or `gh` isn't signed in, leave the flag out and say the timing was not measured. Never widen the query.

### 2. Measure
From the repository root:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/collect_stats.py" . --out /tmp/ai-readiness-stats.json
```

- If `${CLAUDE_SKILL_DIR}` is not available (for example in the Claude app), find `collect_stats.py` inside the skill folder and use that path.
- Python 3.8+, standard library only. Without git, history-based areas are marked not measured.
- Deterministic: the same repository state gives the same JSON and scores.

**If the script cannot run at all:** inspect the repository with read-only commands using [rubric.md](rubric.md), write `ai-readiness-report.md` by hand, and write **"not scored (helper script unavailable)"** for every score. Do not produce the HTML report in that case.

### 3. Read the JSON

| JSON field | What it holds |
| --- | --- |
| `scores.headline_questions` | Three headline questions, yes / partial / not tested / no, with evidence |
| `scores.areas` | 12 areas, 0-3 each, with `kind`, checks (each with a stable `id`), evidence, gaps and `not_measured` |
| `scores.overall_score_out_of_100`, `grade`, `enforcement_score_out_of_100` | Overall score, grade, and the score from deterministic checks only. `scores.grade_cap_reason` says why a grade was capped |
| `scores.top_risks` | The three worst problems in plain words, measured ones first: the risk, what it means for shipping speed and for breakage |
| `scores.fix_plan` | Every failed check with a ready-to-paste fix (file, snippet) from a fixed library keyed by check id |
| `scores.gaps_ranked` | Gaps phrased as what the agent can break without anything catching it, enforcement first |
| `agent_constraints.code_hygiene` | Dead-code, unused-dependency, duplication and complexity tools: configured, in PR CI, in hooks, allowed to fail, and the optional `knip_run` |
| `method.enforcement.traced_checks` | Architecture checks traced from CI steps and hooks through package scripts, make targets and local files; schedule-only checks are listed separately |
| `agent_constraints.ci_gates` | CI files, pull-request triggers, gate steps allowed to fail, and informational (reporting) steps |
| `evolvability_fitness_functions.agent_hooks` | Agent hooks committed in the repo; user-level hooks can't be seen |
| `flow` | Where pull request time goes: `stages` (share of hours in review, rework, checks and waiting to merge), `hold_up` and its one `fix`. Never scored. `status` is "not measured" without the optional export |
| `generated_files`, `delivery.source_only` | Generated files excluded from size and commit stats, and the source-only commit numbers |
| `hotspots.*`, `code_health.possible_committed_secrets` | Most-changed and largest files; possible secrets (paths only, each marked `likely` or `review`) |

### 4. Spot-check, read-only
Open the files the JSON points to: agent instruction files, ADRs, CI workflows, the top hotspots. If an architecture or hygiene check runs only on a schedule or is allowed to fail, say it does not block pull requests. Use source-only commit numbers when generated files were excluded. If what you see contradicts the JSON, write both in a spot-check note and do not change the score. Tests are not run: write "not measured". The app is not started: never say it runs. Possible secrets are found by pattern: call them possible, never confirmed.

### 5. Write your explanations
Write `/tmp/ai-readiness-notes.json`. Every field is optional; the reports are complete without it. Keep each note short, plain, and cite JSON fields. See [report-template.md](report-template.md).

```json
{
  "summary": "Two or three plain sentences for a CEO, citing fields.",
  "areas": {"tests": "What the evidence means for this team (cite scores.areas[tests])."},
  "spot_checks": [{"area": "gates", "note": "What you saw in a file that the JSON can't show. Score unchanged."}],
  "next_steps": ["One concrete suggestion that follows from the fix plan."]
}
```

### 6. Render both reports
```
python3 "${CLAUDE_SKILL_DIR}/scripts/render_report.py" --stats /tmp/ai-readiness-stats.json --explanations /tmp/ai-readiness-notes.json --html ai-readiness-report.html --md ai-readiness-report.md
```

The renderer is deterministic and offline. It builds the one-page CEO summary (score dial, enforcement score, red/amber/green headline answers, top 3 risks and what they mean for shipping speed and breakage), where pull request time goes (if measured), the area table, the fix plan with snippets, the comparison with public repositories, detailed findings, the trust line and the closing offer. Do not edit the generated files by hand.

### 7. Finish
Open `ai-readiness-report.html` in the browser if you can (`open` on macOS, `xdg-open` on Linux, `start` on Windows); otherwise give its full path. Tell the user the overall score, the enforcement score and the three top risks in one short paragraph. If `flow.status` is "measured", lead with `flow.hold_up.title` and its fix. Then mention the Print / save as PDF button for sharing.

An example from a public repository is in [examples/sample-report.md](examples/sample-report.md).
