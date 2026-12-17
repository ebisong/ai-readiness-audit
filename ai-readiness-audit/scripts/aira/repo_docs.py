"""ai-readiness-audit helper: documentation, AI setup and code-health signals."""

import os
import re

from .common import line_count, read_text, run_git


def docs_signals(repo, files):
    lower_map = {f.lower(): f for f in files}

    def find_root(names):
        return [lower_map[n.lower()] for n in names if n.lower() in lower_map and "/" not in lower_map[n.lower()]]

    readmes = [f for f in files if re.match(r"(?i)^readme(\.[a-z]+)?$", f)]
    readme_info = []
    for r in readmes:
        t = read_text(repo, r) or ""
        readme_info.append(
            {
                "path": r,
                "lines": line_count(t),
                "mentions_setup_or_install": bool(re.search(r"(?i)install|setup|getting started|quick ?start", t)),
                "mentions_tests": bool(re.search(r"(?i)\btest", t)),
                "mentions_architecture": bool(re.search(r"(?i)architect|structure|design|overview", t)),
            }
        )
    docs_dirs = sorted({f.split("/")[0] for f in files if re.match(r"(?i)^(docs?|documentation|wiki)/", f)})
    adr = [
        f
        for f in files
        if re.search(r"(?i)(^|/)(docs?/)?(adr|adrs|decisions|architecture)(/|$)|(^|/)adr[-_]", f)
        and f.lower().endswith((".md", ".mdx", ".rst", ".adoc", ".txt"))
    ]
    arch_docs = [f for f in files if re.search(r"(?i)(^|/)(architecture|design|system[-_]overview)[^/]*\.md$", f)]
    pr_templates = [f for f in files if re.search(r"(?i)pull_request_template(\.md)?$|PULL_REQUEST_TEMPLATE/", f)]
    issue_templates = [f for f in files if re.search(r"(?i)ISSUE_TEMPLATE", f)]
    contributing = [f for f in files if re.match(r"(?i)^((docs?/)?|\.github/)contributing(\.[a-z]+)?$", f)]
    changelog = find_root(["CHANGELOG.md", "CHANGES.md", "HISTORY.md"])
    md_files = [f for f in files if f.lower().endswith((".md", ".mdx", ".rst"))]
    return {
        "readme_info": readme_info,
        "docs_dirs": docs_dirs,
        "adr": adr,
        "arch_docs": arch_docs,
        "pr_templates": pr_templates,
        "issue_templates": issue_templates,
        "contributing": contributing,
        "changelog": changelog,
        "md_files": md_files,
    }


def ai_setup_signals(repo, files):
    ai_candidates = {
        "CLAUDE.md": [f for f in files if os.path.basename(f) == "CLAUDE.md"],
        "AGENTS.md": [f for f in files if os.path.basename(f) == "AGENTS.md"],
        "Cursor rules": [f for f in files if f == ".cursorrules" or f.startswith(".cursor/rules/")],
        "GitHub Copilot instructions": [f for f in files if f == ".github/copilot-instructions.md" or f.startswith(".github/instructions/")],
        "Windsurf rules": [f for f in files if os.path.basename(f) == ".windsurfrules"],
        "Gemini": [f for f in files if os.path.basename(f) == "GEMINI.md"],
        "Other AI config": [f for f in files if f.startswith(".claude/") or f in (".aider.conf.yml", ".clinerules") or f.startswith(".clinerules/")],
    }
    ai_setup = {}
    for k, paths in ai_candidates.items():
        entries = []
        for p in paths[:10]:
            t = read_text(repo, p) or ""
            entries.append(
                {
                    "path": p,
                    "lines": line_count(t),
                    "mentions_tests_or_commands": bool(re.search(r"(?i)\b(test|build|lint|run|npm|pnpm|yarn|pytest|make)\b", t)),
                    "mentions_architecture_or_structure": bool(re.search(r"(?i)architect|structure|folder|director|module|convention", t)),
                }
            )
        ai_setup[k] = entries
    return {"ai_setup": ai_setup}


def code_health_signals(repo, files, fset, pkg_json):
    lint_cfg = [
        f
        for f in files
        if re.search(
            r"(^|/)(\.eslintrc(\..+)?|eslint\.config\.[cm]?[jt]s|biome\.jsonc?|\.rubocop\.yml|ruff\.toml|\.ruff\.toml|"
            r"\.pylintrc|setup\.cfg|\.golangci\.ya?ml|\.flake8|clippy\.toml|\.swiftlint\.yml|phpstan\.neon(\.dist)?|"
            r"\.stylelintrc(\..+)?|deno\.jsonc?)$",
            f,
        )
    ]
    if "pyproject.toml" in fset and re.search(r"\[tool\.(ruff|pylint|flake8|black)", read_text(repo, "pyproject.toml") or ""):
        lint_cfg.append("pyproject.toml")
    if pkg_json and any(k in pkg_json for k in ("eslintConfig",)):
        lint_cfg.append("package.json:eslintConfig")
    fmt_cfg = [
        f
        for f in files
        if re.search(
            r"(^|/)(\.prettierrc(\..+)?|prettier\.config\.[cm]?js|\.editorconfig|biome\.jsonc?|\.rustfmt\.toml|"
            r"rustfmt\.toml|\.clang-format|\.scalafmt\.conf|\.rubocop\.yml|ruff\.toml)$",
            f,
        )
    ]
    if pkg_json and "prettier" in pkg_json:
        fmt_cfg.append("package.json:prettier")
    if "pyproject.toml" in fset and re.search(r"\[tool\.black", read_text(repo, "pyproject.toml") or ""):
        fmt_cfg.append("pyproject.toml:black")
    if "pyproject.toml" in fset and re.search(r"\[tool\.ruff", read_text(repo, "pyproject.toml") or ""):
        fmt_cfg.append("pyproject.toml:ruff (ruff format)")
    scripts = (pkg_json.get("scripts") or {}) if pkg_json else {}
    lint_scripts = {k: v for k, v in scripts.items() if re.search(r"(^|:)(lint|check)", k) and isinstance(v, str)}
    fmt_scripts = {k: v for k, v in scripts.items() if "format" in k or k == "fmt"}
    lint_tools_re = re.compile(r"(?i)\b(eslint|biome|oxlint|vp (lint|check)|ruff|pylint|flake8|rubocop|golangci|standard|xo|deno lint)\b")
    fmt_tools_re = re.compile(r"(?i)\b(prettier|biome|oxfmt|vp (fmt|check)|black|ruff format|gofmt|rustfmt|rubocop)\b")
    lint_via_scripts = [k + ": " + v[:80] for k, v in lint_scripts.items() if lint_tools_re.search(v)]
    fmt_via_scripts = [k + ": " + (v[:80] if isinstance(v, str) else "") for k, v in fmt_scripts.items() if isinstance(v, str) and fmt_tools_re.search(v)]
    lint_cfg += ["package.json scripts." + x for x in lint_via_scripts]
    fmt_cfg += ["package.json scripts." + x for x in fmt_via_scripts]
    typed = [f for f in files if re.search(r"(^|/)(tsconfig(\..+)?\.json|mypy\.ini|pyrightconfig\.json|\.pyre_configuration)$", f)]
    type_signals = []
    if "pyproject.toml" in fset and re.search(r"\[tool\.(mypy|pyright)", read_text(repo, "pyproject.toml") or ""):
        type_signals.append("pyproject.toml type checker config")
    lockfiles = [
        f
        for f in files
        if re.search(
            r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|poetry\.lock|uv\.lock|Pipfile\.lock|"
            r"requirements\.txt|Gemfile\.lock|Cargo\.lock|go\.sum|composer\.lock|pubspec\.lock)$",
            f,
        )
    ]
    dependabot = [f for f in files if re.match(r"^\.github/(dependabot|renovate)\.ya?ml$|^(renovate\.json|\.renovaterc(\.json)?)$", f)]
    lock_age = {}
    for lf in lockfiles[:5]:
        d = run_git(repo, ["log", "-1", "--format=%ad", "--date=short", "--", lf])
        if d and d.strip():
            lock_age[lf] = d.strip()
    dep_counts = {}
    if pkg_json:
        dep_counts["dependencies"] = len(pkg_json.get("dependencies") or {})
        dep_counts["devDependencies"] = len(pkg_json.get("devDependencies") or {})
        scripts = pkg_json.get("scripts") or {}
        dep_counts["scripts"] = sorted(scripts.keys())[:40]
        dep_counts["engines"] = pkg_json.get("engines")
    return {
        "lint_cfg": lint_cfg,
        "fmt_cfg": fmt_cfg,
        "scripts": scripts,
        "typed": typed,
        "type_signals": type_signals,
        "lockfiles": lockfiles,
        "dependabot": dependabot,
        "lock_age": lock_age,
        "dep_counts": dep_counts,
    }
