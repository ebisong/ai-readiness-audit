"""ai-readiness-audit helper: which CI files really run tests, as opposed to mentioning the word."""

import re

from .ciparse import load_package_scripts, makefile_recipes
from .citrace import trace_command
from .common import read_text
from .workflows import workflow_steps

TEST_RUN_RE = re.compile(
    r"(?i)(\b(pytest|py\.test|unittest|jest|vitest|mocha|rspec|phpunit|pest|tox|nox|gotestsum|ctest|playwright test|cypress run)\b"
    r"|\b(go|cargo|dotnet|deno|bun|swift|mix|rails|flutter|bazel) test\b"
    r"|\b(npm|pnpm|yarn|bun)\b[^\n]*?[\s:]tests?\b|\bnpm t\b"
    r"|\b(make|just|turbo|nx|rake|composer)\b[^\n]*?[\s:\-]tests?\b"
    r"|\b(bash|sh|python3?|node|tsx|bun) \S*\btests?\b\S*\.(sh|py|[cm]?[jt]s)\b"
    r"|\b(mvnw?|gradlew?)\b[^\n]*\b(test|verify|check)\b)"
)
NOT_A_RUN_RE = re.compile(r"(?i)^\s*(#|//|echo\b|printf\b|-?\s*name\s*:)|\b(install|add)\b")
TEST_ACTION_RE = re.compile(r"(?m)^\s*(?:-\s*)?uses\s*:\s*['\"]?cypress-io/github-action")


def commands(text):
    """The commands in a script, one per line, without comments, printed text or package installs."""
    parts = [cmd for line in text.splitlines() for cmd in re.split(r"&&|;", line)]
    return "\n".join(cmd for cmd in parts if not NOT_A_RUN_RE.search(cmd))


def ci_files_running_tests(repo, files, fset, ci_files):
    scripts = load_package_scripts(repo, files)
    recipes = makefile_recipes(repo, fset)
    out = []
    for f in ci_files:
        text = read_text(repo, f) or ""
        github = f.startswith(".github/workflows/")
        runs = "\n".join(s["run"] for s in workflow_steps(f, text)) if github else text
        runs = commands(runs)
        _, chain = trace_command(repo, fset, runs, scripts, recipes)
        # Each chain entry is a repo file, "make target", or "label: script text".
        reached = [read_text(repo, c) or "" if c in fset else c.split(": ", 1)[-1] for c in chain]
        reached += [recipes.get(c[5:], "") for c in chain if c.startswith("make ")]
        if (github and TEST_ACTION_RE.search(text)) or any(TEST_RUN_RE.search(commands(t)) for t in [runs] + reached):
            out.append(f)
    return out
