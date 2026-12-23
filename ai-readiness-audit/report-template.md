# Report structure and how to write the explanations

Both reports are produced by `scripts/render_report.py` from the measured JSON. You don't write the reports by hand; you write short explanations in `/tmp/ai-readiness-notes.json`, and the renderer places them, always labelled as Claude's.

## What the reports contain (in this order)

1. **One-page summary for a CEO:** score dial and grade, enforcement score, a one-line verdict, the three headline questions in red, amber or green with plain answers, the top 3 risks (each with what it means for shipping speed and for breakage), and the first fix for each risk.
2. **What is slowing you down** (only with the optional pull request timing): the biggest hold-up, how the time splits, and the one fix to make first.
3. **Scores by area:** all 12 areas with a plain description and score.
4. **Fix plan with ready-to-paste fixes:** every failed check in order, grouped into weeks, each with the file to create or change and a snippet.
5. **How this compares:** this repository next to expressjs/express, honojs/hono and the synthetic well-guarded fixture, all measured with the same helper version.
6. **Possible committed secrets:** paths and line numbers, likely ones first. Never a value.
7. **Detailed findings for engineers:** each check, met or not, with its evidence and id, plus "not measured" items and your notes.
8. **Trust line and closing offer.**

The Markdown report has the same content in the same order, for engineers and agents.

## Writing the explanations

```json
{
  "summary": "2-3 sentences. What the score means for this team, in plain words. Cite fields.",
  "areas": {
    "architecture_enforcement": "What the evidence means here, citing method.enforcement.traced_checks.",
    "code_hygiene_guards": "Which tools run where, citing agent_constraints.code_hygiene."
  },
  "spot_checks": [{"area": "gates", "note": "Something you saw in a file that the JSON can't show. Score unchanged."}],
  "next_steps": ["A concrete suggestion that follows from scores.fix_plan."]
}
```

Rules for the notes:
- Explain and cite; never restate a number differently from the JSON or suggest a different score.
- Gloss technical terms the first time: CI (checks that run on every change), lint (automatic style and bug-pattern checks), ADR (a short record of an architecture decision), hook (a check that runs before a commit or when an agent finishes).
- Say "not measured" where the JSON does.
- Area keys: `agent_harness`, `boundary_policy`, `architecture_enforcement`, `guard_proof`, `tests`, `static_checks`, `code_hygiene_guards`, `gates`, `environment`, `context_size`, `specs_decisions`, `change_review`.
