"""ai-readiness-audit helper: what each pull request hold-up means, and the one fix to make first."""

# hold-up id: (plain sentence, fix or None)
HOLD_UPS = {
    "none": ("Pull requests are not your hold-up. Half of them merge within an hour, so look at the work before they open.", None),
    "review": (
        "Finished code waits for a person to review it.",
        {
            "title": "Move the mechanical review comments into checks",
            "file": "Claude prompt",
            "language": "text",
            "snippet": """Read the review comments on our last 30 merged pull requests. For each one, read the discussion
(gh pr view NUMBER --comments) and the comments on lines (gh api repos/OWNER/REPO/pulls/NUMBER/comments).
Group them by what they ask for. For each group a machine could have caught, such as style, a missing
test, a forbidden import or a file that is too long, propose one lint rule, test or CI check that fails
on it. Start with the group that came up most. Add that check with an example that proves it fails.
List the comments that need a person's judgment separately, and leave those to reviewers.
""",
        },
    ),
    "rework": (
        "Code keeps changing after the pull request opens, so problems are found late.",
        {
            "title": "Give agents one fast command to run before they open a pull request",
            "file": "CLAUDE.md (add, and the same text in AGENTS.md)",
            "language": "markdown",
            "snippet": """## Before you open a pull request
Run `npm run check` (use this repo's own command). It runs lint, types and the tests, and should finish in
under two minutes. If anything fails, fix it and run it again. Do not open the pull request until it passes.
If a reviewer or CI finds something this command missed, add a check for it in the same pull request.
""",
        },
    ),
    "spread": (
        "Small changes touch many files, and the code keeps changing after the pull request opens.",
        {
            "title": "Give the most tangled part one way in, and a check that enforces it",
            "file": "Claude prompt",
            "language": "text",
            "snippet": """Find the files that most often change together in our last 200 commits (git log --name-only).
Pick the one group that causes the most multi-file changes. Propose a folder for it with a single public
entry file, and list which other files import its insides today. Move one caller to the entry file.
Then add an import rule that fails CI when new code reaches past the entry file, with a planted
violation that proves it fails. Record today's exceptions in a list that may only shrink.
""",
        },
    ),
    "checks": (
        "Finished code waits for automatic checks to run.",
        {
            "title": "Run only the tests a change affects, and the full set after merge",
            "file": "your pull request CI step",
            "language": "bash",
            "snippet": """# Use the line that matches your test runner on pull requests. Keep the full run on main.
npx vitest run --changed origin/main
npx jest --changedSince=origin/main
pytest --testmon            # needs pytest-testmon and its cache file saved between runs
# The checkout needs history: actions/checkout with fetch-depth: 0
# If the full run on main fails, stop merging until it is fixed.
""",
        },
    ),
    "merge": (
        "Pull requests that look finished wait for someone to press merge.",
        {
            "title": "Merge automatically once the required checks pass",
            "file": "GitHub settings",
            "language": "bash",
            "snippet": """# First make your checks (and any review you want) required on main, or this merges unchecked code.
gh api -X PATCH repos/OWNER/REPO -F allow_auto_merge=true
# Then, for each pull request:
gh pr merge NUMBER --auto --squash
""",
        },
    ),
}
