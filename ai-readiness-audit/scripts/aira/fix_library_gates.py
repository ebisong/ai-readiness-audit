"""ai-readiness-audit helper: ready-to-paste fixes for CI gates, tests and static checks, keyed by check id.

Each entry has a title and either one "any" variant or per-ecosystem variants ("js", "python", "go").
A variant is (file, language, snippet).
"""

from .fix_snippets import CI_GO, CI_JS, CI_PY, HUSKY, PRECOMMIT_PY, STOP_HOOK, WF

FIXES_GATES = {
    "gates.ci": {
        "title": "Add a CI workflow that runs lint, types and tests",
        "js": (WF, "yaml", CI_JS),
        "python": (WF, "yaml", CI_PY),
        "go": (WF, "yaml", CI_GO),
    },
    "gates.ci_on_pr": {
        "title": "Run CI on every pull request",
        "any": (
            WF,
            "yaml",
            """
on:
  pull_request:
  push:
    branches: [main]
# Then in GitHub: Settings > Branches > add a rule for main > "Require status checks to pass".
""",
        ),
    },
    "gates.hooks": {
        "title": "Check changes locally and when the agent finishes",
        "js": (".claude/settings.json (agent hook) and .husky/pre-commit (git hook)", "json", STOP_HOOK + HUSKY),
        "python": (
            ".pre-commit-config.yaml (git hook; pip install pre-commit && pre-commit install)",
            "yaml",
            PRECOMMIT_PY,
        ),
        "any": (".claude/settings.json", "json", STOP_HOOK.replace("npm run check", "make check")),
    },
    "gates.no_soft_fail": {
        "title": "Make gate steps fail the build",
        "any": (
            WF,
            "yaml",
            """
# Remove these from test, lint, typecheck and build steps:
#   continue-on-error: true
#   ... || true
# Reporting steps (comments, issues) may keep them.
      - run: npm test   # no continue-on-error, no || true
""",
        ),
    },
    "tests.files": {
        "title": "Ask Claude for characterization tests on the riskiest files",
        "any": (
            "Claude prompt",
            "text",
            """
Read hotspots.top_risk_files in /tmp/ai-readiness-stats.json. For the top three files, write
characterization tests that pin down current behaviour (inputs, outputs, error cases) without
changing the code. Use the existing test runner. Run the tests and make them pass.
""",
        ),
    },
    "tests.command": {
        "title": "Give the repo one test command",
        "js": (
            "package.json",
            "json",
            """
{
  "scripts": {
    "test": "vitest run",
    "check": "npm run lint && npm run typecheck && npm test"
  }
}
""",
        ),
        "python": (
            "Makefile",
            "make",
            """
test:
	pytest -q
check:
	ruff check . && ruff format --check . && pytest -q
""",
        ),
        "go": ("Makefile", "make", "test:\n\tgo test ./...\n"),
    },
    "tests.ci": {
        "title": "Run the tests in CI",
        "js": (WF, "yaml", "      - run: npm test\n"),
        "python": (WF, "yaml", "      - run: pytest -q\n"),
        "go": (WF, "yaml", "      - run: go test ./...\n"),
    },
    "tests.ratio": {
        "title": "Grow tests where the agent edits most",
        "any": (
            "Claude prompt",
            "text",
            """
List the five most-changed source files from hotspots.most_changed_files in /tmp/ai-readiness-stats.json.
For each, add tests for the behaviour that has changed most often (check git log -p for that file).
Do not change production code. Show the before and after test-to-source line ratio.
""",
        ),
    },
    "static.lint": {
        "title": "Add a linter",
        "js": (
            "eslint.config.mjs",
            "js",
            """
import js from "@eslint/js";
import tseslint from "typescript-eslint";

export default tseslint.config(js.configs.recommended, ...tseslint.configs.recommended);
""",
        ),
        "python": ("ruff.toml", "toml", 'line-length = 120\n[lint]\nselect = ["E", "F", "W", "I", "B"]\n'),
        "go": (".golangci.yml", "yaml", "linters:\n  enable: [govet, staticcheck, errcheck, unused]\n"),
    },
    "static.format": {
        "title": "Add a formatter and check it",
        "js": (".prettierrc + package.json", "json", '{ "scripts": { "format:check": "prettier --check ." } }\n'),
        "python": (WF, "yaml", "      - run: ruff format --check .\n"),
        "go": (WF, "yaml", '      - run: test -z "$(gofmt -l .)"\n'),
    },
    "static.lint_in_ci": {
        "title": "Run lint in CI",
        "js": (WF, "yaml", "      - run: npm run lint\n"),
        "python": (WF, "yaml", "      - run: ruff check .\n"),
        "go": (WF, "yaml", "      - uses: golangci/golangci-lint-action@v6\n"),
    },
    "static.strict_types": {
        "title": "Turn on strict type checking",
        "js": (
            "tsconfig.json",
            "json",
            """
{
  "compilerOptions": { "strict": true, "noUncheckedIndexedAccess": true, "noImplicitOverride": true }
}
// add  "typecheck": "tsc --noEmit"  to package.json scripts and run it in CI
""",
        ),
        "python": ("pyproject.toml", "toml", "[tool.mypy]\nstrict = true\n# CI: mypy src\n"),
        "any": (
            "Claude prompt",
            "text",
            "Turn on the strictest type-check mode this language supports and fix the errors it reports, one module at a time.\n",
        ),
    },
}
