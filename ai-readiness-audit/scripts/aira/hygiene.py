"""ai-readiness-audit helper: code hygiene guards (dead code, unused dependencies, duplication, complexity).

The question is not how much dead code exists today. It is whether a deterministic check
stops an agent from adding more: a tool that runs in a pull-request gate or a local hook
and fails the build. Commands are traced the same way as architecture checks.
"""

import json
import re

from .agent_hooks import agent_hook_files_list
from .ciparse import load_package_scripts, makefile_recipes
from .citrace import LOCAL_FILE_RE, PM_RUN_RE, PM_SKIP
from .common import read_text
from .workflows import workflow_steps, workflow_triggers

CATEGORIES = ("dead_code", "unused_dependencies", "duplication", "complexity")


# (tool, categories, command regex). A match in traced command text means the tool runs.
COMMAND_TOOLS = [
    ("knip", ("dead_code", "unused_dependencies"), r"\bknip\b"),
    ("ts-prune", ("dead_code",), r"\bts-prune\b"),
    ("ts-unused-exports", ("dead_code",), r"\bts-unused-exports\b"),
    ("unimported", ("dead_code", "unused_dependencies"), r"\bunimported\b"),
    ("depcheck", ("unused_dependencies",), r"\bdepcheck\b"),
    ("deptry", ("unused_dependencies",), r"\bdeptry\b"),
    ("cargo-udeps", ("unused_dependencies",), r"\bcargo[- ]udeps\b"),
    ("cargo-machete", ("unused_dependencies",), r"\bcargo[- ]machete\b"),
    ("jscpd", ("duplication",), r"\bjscpd\b"),
    ("vulture", ("dead_code",), r"\bvulture\b"),
    ("deadcode (Go)", ("dead_code",), r"x/tools/cmd/deadcode|(^|[\s;&|])deadcode\s"),
    ("staticcheck", ("dead_code",), r"\bstaticcheck\b"),
    ("radon", ("complexity",), r"\bradon\s+(cc|mi)\b"),
    ("xenon", ("complexity",), r"\bxenon\b"),
    ("lizard", ("complexity",), r"\blizard\b"),
    ("gocyclo", ("complexity",), r"\bgocyclo\b"),
    ("gocognit", ("complexity",), r"\bgocognit\b"),
]


CONFIG_FILES = {
    "knip": re.compile(r"(^|/)\.?knip(\.config)?\.(json|jsonc|ts|js|mjs|cjs)$"),
    "jscpd": re.compile(r"(^|/)\.jscpd\.json$"),
    "vulture": re.compile(r"(^|/)(\.vulture[^/]*|vulture_whitelist\.py|whitelist\.py)$"),
    "golangci-lint": re.compile(r"(^|/)\.golangci\.(ya?ml|toml|json)$"),
    "staticcheck": re.compile(r"(^|/)staticcheck\.conf$"),
}


ESLINT_CFG_RE = re.compile(r"(^|/)(eslint\.config\.(js|mjs|cjs|ts|mts)|\.eslintrc(\.(js|cjs|json|ya?ml))?)$")


ON = r"""['"]?\s*[:=,]\s*\[?\s*(['"]error['"]|2\b)"""


ESLINT_RULES = [
    (
        "complexity",
        r"""['"]?(complexity|max-lines|max-lines-per-function|max-depth|max-statements|max-nested-callbacks|sonarjs/cognitive-complexity)""" + ON,
    ),
    ("duplication", r"""['"]?(sonarjs/no-identical-functions|sonarjs/no-duplicated-branches)""" + ON),
    ("dead_code", r"""['"]?(unused-imports/no-unused-imports|import/no-unused-modules|sonarjs/no-dead-store)""" + ON),
]


RUFF_COMPLEXITY_RE = re.compile(r"""(?s)(select|extend-select)\s*=\s*\[[^\]]*['"](C90|C901|PLR091\d|PLR1702)""")


GOLANGCI_RE = [
    ("dead_code", r"\b(unused|deadcode)\b"),
    ("duplication", r"\bdupl\b"),
    ("complexity", r"\b(gocyclo|gocognit|cyclop|funlen|nestif)\b"),
]


def _expand(repo, fset, cmd, scripts, recipes, pkg_dir="", depth=0, seen=None):
    """Return the command text plus everything it resolves to (scripts, make recipes, local files)."""
    seen = set() if seen is None else seen
    out = [cmd]
    if depth > 5:
        return out
    for m in PM_RUN_RE.finditer(cmd):
        name = m.group(1)
        key = (pkg_dir, name) if (pkg_dir, name) in scripts else ("", name)
        if name in PM_SKIP or key not in scripts or ("s", key) in seen:
            continue
        seen.add(("s", key))
        out += _expand(repo, fset, scripts[key], scripts, recipes, key[0], depth + 1, seen)
    for m in re.finditer(r"\bmake\s+([A-Za-z0-9_./\-]+)", cmd):
        tgt = m.group(1)
        if tgt in recipes and ("m", tgt) not in seen:
            seen.add(("m", tgt))
            out += _expand(repo, fset, recipes[tgt], scripts, recipes, pkg_dir, depth + 1, seen)
    for m in LOCAL_FILE_RE.finditer(cmd):
        p = m.group(1)[2:] if m.group(1).startswith("./") else m.group(1)
        target = next((c for c in [p] + ([pkg_dir + "/" + p] if pkg_dir else []) if c in fset), None)
        if target and ("f", target) not in seen:
            seen.add(("f", target))
            out += _expand(repo, fset, read_text(repo, target) or "", scripts, recipes, pkg_dir, depth + 1, seen)
    if re.search(r"\blint-staged\b", cmd) and ("f", "lint-staged") not in seen:
        seen.add(("f", "lint-staged"))
        for f in sorted(x for x in fset if re.match(r"^\.lintstagedrc(\.\w+)?$|^lint-staged\.config\.\w+$", x)):
            out.append(read_text(repo, f) or "")
        pj = _package_json(repo, fset)
        if isinstance(pj.get("lint-staged"), dict):
            out.append(json.dumps(pj["lint-staged"]))
    return out


def _package_json(repo, fset):
    if "package.json" not in fset:
        return {}
    try:
        pj = json.loads(read_text(repo, "package.json") or "{}")
        return pj if isinstance(pj, dict) else {}
    except ValueError:
        return {}


def _linter_hygiene(repo, files, fset):
    """Hygiene categories that come from linter configuration: {linter: (categories, evidence files)}."""
    found = {}
    pj = _package_json(repo, fset)
    eslint_texts = [(f, read_text(repo, f) or "") for f in files if ESLINT_CFG_RE.search(f) and "node_modules" not in f]
    if isinstance(pj.get("eslintConfig"), dict):
        eslint_texts.append(("package.json eslintConfig", json.dumps(pj["eslintConfig"])))
    for f, t in eslint_texts:
        for cat, rx in ESLINT_RULES:
            if re.search(rx, t):
                cats, ev = found.setdefault("eslint", (set(), set()))
                cats.add(cat)
                ev.add(f)
    for f in ("ruff.toml", ".ruff.toml", "pyproject.toml"):
        if f in fset and RUFF_COMPLEXITY_RE.search(read_text(repo, f) or ""):
            cats, ev = found.setdefault("ruff", (set(), set()))
            cats.add("complexity")
            ev.add(f)
    for f in ("setup.cfg", ".flake8", "tox.ini"):
        if f in fset and re.search(r"(?m)^\s*max-complexity\s*=", read_text(repo, f) or ""):
            cats, ev = found.setdefault("flake8", (set(), set()))
            cats.add("complexity")
            ev.add(f)
    for f in sorted(x for x in files if CONFIG_FILES["golangci-lint"].search(x)):
        t = read_text(repo, f) or ""
        cats, ev = found.setdefault("golangci-lint", (set(), set()))
        ev.add(f)
        for cat, rx in GOLANGCI_RE:
            if re.search(rx, t):
                cats.add(cat)
    if "go.mod" in fset and "golangci-lint" not in found:
        found["golangci-lint"] = ({"dead_code"}, {"golangci-lint defaults (unused is on by default)"})
    return found


LINTER_CMD = {
    "eslint": r"\beslint\b|\bnext\s+lint\b",
    "ruff": r"\bruff\b(?!\s+format)",
    "flake8": r"\bflake8\b",
    "golangci-lint": r"\bgolangci-lint\b",
}


def _tools_in(text, linters):
    hits = {}
    for tool, cats, rx in COMMAND_TOOLS:
        if re.search(rx, text):
            hits[tool] = set(cats)
    for linter, (cats, _ev) in linters.items():
        if cats and re.search(LINTER_CMD[linter], text):
            hits["%s (hygiene rules)" % linter] = set(cats)
    return hits


def _configured(repo, files, fset, linters):
    pj = _package_json(repo, fset)
    deps = set()
    for k in ("dependencies", "devDependencies"):
        if isinstance(pj.get(k), dict):
            deps |= set(pj[k])
    scripts = json.dumps(pj.get("scripts") or {})
    py = " ".join(read_text(repo, f) or "" for f in ("pyproject.toml", "requirements-dev.txt", "dev-requirements.txt", "setup.cfg") if f in fset)
    out = set()
    for tool, _cats, rx in COMMAND_TOOLS:
        name = tool.split(" ")[0]
        if name in deps or re.search(rx, scripts) or re.search(rx, py):
            out.add(tool)
    for tool, rx in CONFIG_FILES.items():
        if any(rx.search(f) for f in files):
            out.add(tool)
    for linter, (cats, _ev) in linters.items():
        if cats:
            out.add("%s (hygiene rules)" % linter)
    return sorted(out)


def _hook_files(files, fset):
    hf = sorted(f for f in files if re.match(r"^(\.husky/(?!_/).+|\.githooks/.+|\.git-hooks/.+)$", f) and not f.endswith(".md"))
    hf += [f for f in (".pre-commit-config.yaml", ".pre-commit-config.yml", "lefthook.yml", "lefthook.yaml") if f in fset]
    return hf


def hygiene_signals(repo, files, fset, ci_files):
    """Find hygiene tools and where they run, and whether a step that runs them may fail without failing the build."""
    scripts = load_package_scripts(repo, files)
    recipes = makefile_recipes(repo, fset)
    linters = _linter_hygiene(repo, files, fset)
    ci = []
    for wf in ci_files:
        text = read_text(repo, wf) or ""
        if not wf.startswith(".github/workflows/"):
            pr = bool(re.search(r"(?i)pull_request|merge_request", text)) or wf in (".gitlab-ci.yml", "Jenkinsfile")
            steps = [
                {
                    "job": None,
                    "name": None,
                    "line": None,
                    "run": text,
                    "soft": bool(re.search(r"allow_failure\s*:\s*true", text)),
                }
            ]
            trig = ["pull_request"] if pr else []
        else:
            trig = workflow_triggers(text)
            steps = [
                dict(
                    s,
                    soft=s["continue_on_error"] or s["allow_failure"] or bool(re.search(r"\|\|\s*(true|:)\s*$", s["run"], re.M)),
                )
                for s in workflow_steps(wf, text)
                if s["run"]
            ]
        gates_pr = bool({"pull_request", "pull_request_target", "merge_group"} & set(trig))
        for st in steps:
            hits = _tools_in("\n".join(_expand(repo, fset, st["run"], scripts, recipes)), linters)
            if hits:
                ci.append(
                    {
                        "ci_file": wf,
                        "job": st["job"],
                        "step": st["name"] or None,
                        "line": st["line"],
                        "gates_pull_requests": gates_pr,
                        "schedule_only": "schedule" in trig and not gates_pr and "push" not in trig,
                        "allowed_to_fail": bool(st["soft"]),
                        "tools": sorted(hits),
                        "categories": sorted(set().union(*hits.values())),
                    }
                )
    hooks = []
    for hf in _hook_files(files, fset) + agent_hook_files_list(files):
        text = read_text(repo, hf) or ""
        hits = _tools_in("\n".join(_expand(repo, fset, text, scripts, recipes)), linters)
        if hits:
            hooks.append({"hook_file": hf, "tools": sorted(hits), "categories": sorted(set().union(*hits.values()))})
    gating = [c for c in ci if c["gates_pull_requests"] and not c["allowed_to_fail"]]
    gated_cats = sorted(set(x for c in gating for x in c["categories"]) | set(x for h in hooks for x in h["categories"]))
    return {
        "tools_configured": _configured(repo, files, fset, linters),
        "linter_hygiene_rules": {k: {"categories": sorted(v[0]), "evidence": sorted(v[1])} for k, v in sorted(linters.items()) if v[0]},
        "in_pr_ci": gating,
        "in_ci_but_allowed_to_fail": [c for c in ci if c["allowed_to_fail"]],
        "in_ci_other_triggers": [c for c in ci if not c["gates_pull_requests"] and not c["allowed_to_fail"]],
        "in_hooks": hooks,
        "categories_gated": gated_cats,
        "categories_all": list(CATEGORIES),
        "note": "Traced from CI run steps and hook files through package scripts, make targets and repo-local files. "
        "Lint rules only count when set to error, because warnings don't fail the build. Whether the tools pass today is not measured unless knip was run with permission.",
    }


def expanded_ci_text(repo, files, fset, ci_files):
    """{ci file: its text plus every package script, make recipe and repo-local file its commands run}."""
    scripts = load_package_scripts(repo, files)
    recipes = makefile_recipes(repo, fset)
    return {wf: "\n".join(_expand(repo, fset, read_text(repo, wf) or "", scripts, recipes)) for wf in ci_files}
