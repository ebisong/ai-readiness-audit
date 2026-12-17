# AI Readiness Audit for Claude Code

A free Claude Code skill that checks whether a codebase is set up for AI coding agents to ship fast **without things breaking**.

A deterministic script measures the repo and scores it. Claude then explains the results, citing the measured data, and says "not measured" when it can't tell. Instructions to an agent only guide it. Checks that run in CI and local gates are what actually constrain it.

## What it answers

1. **Agent harness:** do agents get clear rules, roles and hooks?
2. **Environment:** can the app be started reproducibly (containers, `.env.example`)?
3. **CI:** do the architecture and quality checks run on every change, and does a missing or skipped check fail?

It also scores 11 areas, including file and folder size budgets, dependency direction, tests, and commit size, plus a separate enforcement score.

## Install

```bash
git clone https://github.com/ebisong/ai-readiness-audit.git
mkdir -p ~/.claude/skills
cp -r ai-readiness-audit/ai-readiness-audit ~/.claude/skills/
```

Then open Claude Code in your repo and run `/ai-readiness-audit`. See [INSTALL.md](INSTALL.md) for details and [examples/sample-report.md](examples/sample-report.md) for a sample report.

## Repo layout

- `ai-readiness-audit/` is the skill itself: `SKILL.md`, `scripts/collect_stats.py`, the rubric, principles and report template.
- `regression-fixtures/` holds small repos used to test the scoring script.

## Want help acting on the results?

Bisong Ventures helps small software teams ship faster with AI without things breaking, and without hiring a full-time CTO. Visit [bisongventures.com](https://bisongventures.com).

## License

MIT. See [LICENSE](LICENSE).
