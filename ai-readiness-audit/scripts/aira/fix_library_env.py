"""ai-readiness-audit helper: ready-to-paste fixes for environment, context size and change review, keyed by check id.

Each entry has a title and either one "any" variant or per-ecosystem variants ("js", "python", "go").
A variant is (file, language, snippet).
"""

from .fix_snippets import DEVCONTAINER, SIZE_BUDGET

FIXES_ENV = {
    "env.container": {
        "title": "Add a devcontainer (and compose for services)",
        "js": (".devcontainer/devcontainer.json", "json", DEVCONTAINER % ("typescript-node:20", "npm ci")),
        "python": (
            ".devcontainer/devcontainer.json",
            "json",
            DEVCONTAINER % ("python:3.12", "pip install -r requirements-dev.txt"),
        ),
        "go": (".devcontainer/devcontainer.json", "json", DEVCONTAINER % ("go:1.22", "go mod download")),
        "any": (
            "compose.yaml",
            "yaml",
            """
services:
  db:
    image: postgres:16
    environment: { POSTGRES_PASSWORD: dev, POSTGRES_DB: app }
    ports: ["5432:5432"]
""",
        ),
    },
    "env.runner": {
        "title": "One command to set up, run and check",
        "any": (
            "Makefile",
            "make",
            """
setup:
	npm ci
dev:
	npm run dev
check:
	npm run lint && npm run typecheck && npm test
""",
        ),
    },
    "env.example": {
        "title": "Document configuration in .env.example",
        "any": (
            ".env.example",
            "bash",
            """
# Copy to .env and fill in. Never commit .env.
DATABASE_URL=postgres://postgres:dev@localhost:5432/app
PORT=3000
# Ask Claude: "List every environment variable this code reads (process.env, os.environ, os.Getenv)
# and add each one here with a placeholder and a one-line comment."
""",
        ),
    },
    "env.reproducible": {
        "title": "Pin tool versions",
        "js": (".nvmrc", "text", "20\n"),
        "python": (".python-version", "text", "3.12\n"),
        "any": (".tool-versions", "text", "nodejs 20.11.1\npython 3.12.2\n"),
    },
    "context.median": {
        "title": "Split long files behind their tests",
        "any": (
            "Claude prompt",
            "text",
            """
Take the largest file in hotspots.largest_source_files from /tmp/ai-readiness-stats.json. Without changing behaviour,
split it into smaller modules of under 300 lines each, grouped by responsibility. Run the tests after each step.
""",
        ),
    },
    "context.soft_budget": {
        "title": "Add a file-size budget check",
        "any": ("scripts/size-budget.sh (run it in CI and the pre-commit hook)", "bash", SIZE_BUDGET),
    },
    "context.hard_budget": {
        "title": "Fail the build above 500 lines (ESLint)",
        "js": (
            "eslint.config.mjs",
            "js",
            """
{ rules: { "max-lines": ["error", { max: 500, skipBlankLines: true, skipComments: true }] } },
""",
        ),
        "any": ("scripts/size-budget.sh", "bash", SIZE_BUDGET),
    },
    "context.depth": {
        "title": "Flatten deep folders",
        "any": (
            "Claude prompt",
            "text",
            """
List folders nested more than 8 levels deep. Propose a flatter layout grouped by feature, with a move plan
that keeps imports working. Do not move anything until I approve the plan.
""",
        ),
    },
    "review.median_size": {
        "title": "Keep changes small",
        "any": (
            "CLAUDE.md (add)",
            "markdown",
            """
## Change size
Keep each change under about 300 lines of source. If a task needs more, stop and propose a split into
separate pull requests, each with its own tests.
""",
        ),
    },
    "review.large_commits": {
        "title": "Fail very large pull requests in CI",
        "any": (
            ".github/workflows/pr-size.yml",
            "yaml",
            """
name: pr-size
on: pull_request
jobs:
  size:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }
      - run: |
          n=$(git diff --numstat "origin/$GITHUB_BASE_REF...HEAD" -- . ':!*lock*' ':!dist' | awk '{s+=$1+$2} END {print s+0}')
          echo "lines changed: $n"
          [ "$n" -le 800 ] || { echo "PR changes $n lines; please split it"; exit 1; }
""",
        ),
    },
    "review.pr_linked": {
        "title": "Require pull requests for main",
        "any": (
            "GitHub CLI (run once, needs admin)",
            "bash",
            """
gh api -X PUT repos/OWNER/REPO/branches/main/protection --input - <<'JSON'
{ "required_status_checks": { "strict": true, "contexts": ["check"] },
  "enforce_admins": false,
  "required_pull_request_reviews": { "required_approving_review_count": 1 },
  "restrictions": null }
JSON
""",
        ),
    },
    "review.messages": {
        "title": "Enforce clear commit messages",
        "any": (
            "commitlint.config.cjs",
            "js",
            """
// npm i -D @commitlint/cli @commitlint/config-conventional ; echo 'npx commitlint --edit "$1"' > .husky/commit-msg
module.exports = { extends: ["@commitlint/config-conventional"] };
""",
        ),
    },
}
