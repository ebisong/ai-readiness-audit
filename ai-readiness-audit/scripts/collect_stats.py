#!/usr/bin/env python3
"""ai-readiness-audit helper: gather read-only git and file stats as JSON.

Standard library only (Python 3.8+). Never modifies the repository, never runs
project code, never uses the network. Secret scanning reports file paths and
line numbers only, never the matched values.

Usage:
  python3 collect_stats.py [REPO_PATH] [--out FILE] [--max-commits N]
"""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

VERSION = "3.1.0"

SKIP_DIRS = {
    ".git", "node_modules", "vendor", "dist", "build", "out", "target",
    ".next", ".nuxt", ".venv", "venv", "env", "__pycache__", "coverage",
    ".cache", ".turbo", "bower_components", "Pods", ".gradle", "bin/Debug",
    "site-packages", ".idea", ".svelte-kit", "tmp",
}
CODE_EXT = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".py",
    ".rb", ".go", ".rs", ".java", ".kt", ".kts", ".swift", ".php", ".cs",
    ".scala", ".ex", ".exs", ".dart", ".c", ".cc", ".cpp", ".h", ".hpp",
    ".m", ".mm", ".sql", ".sh", ".clj", ".lua", ".r",
}
MAX_READ_BYTES = 1_000_000

TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs|e2e|cypress|playwright|testing)(/|$)"
    r"|(^|/)(test_[^/]+|[^/]+_test|[^/]+\.(test|spec)|[^/]+_spec)\.[a-z]+$"
    r"|(^|/)conftest\.py$",
    re.IGNORECASE,
)
NON_PRODUCT_RE = re.compile(
    r"(^|/)(examples?|samples?|demos?|docs?|fixtures?|benchmarks?|scripts|website|site)/",
    re.IGNORECASE,
)
GENERATED_RE = re.compile(
    r"(^|/)(dist|build|vendor|node_modules)/|\.min\.(js|css)$|\.pb\.go$|"
    r"_pb2\.py$|\.generated\.|\.g\.dart$|\.d\.ts$",
    re.IGNORECASE,
)


def run_git(repo, args, timeout=60):
    try:
        p = subprocess.run(
            ["git", "-C", repo, "-c", "core.quotepath=off"] + args,
            capture_output=True, text=True, errors="replace", timeout=timeout,
        )
        if p.returncode != 0:
            return None
        return p.stdout
    except Exception:
        return None


def list_files(repo):
    out = run_git(repo, ["ls-files", "-z"])
    if out is not None:
        files = [f for f in out.split("\0") if f]
        # also include untracked-but-not-ignored files (e.g. a new CLAUDE.md)
        extra = run_git(repo, ["ls-files", "-z", "--others", "--exclude-standard"])
        if extra:
            files += [f for f in extra.split("\0") if f and f not in files]
        return sorted(set(files)), "git"
    files = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            files.append(os.path.relpath(os.path.join(root, n), repo))
    return sorted(files), "walk"


def is_skipped(path):
    parts = path.split("/")
    return any(p in SKIP_DIRS for p in parts[:-1])


def read_text(repo, path):
    full = os.path.join(repo, path)
    try:
        if os.path.islink(full) or os.path.getsize(full) > MAX_READ_BYTES:
            return None
        with open(full, "rb") as fh:
            data = fh.read()
        if b"\0" in data[:8000]:
            return None
        return data.decode("utf-8", errors="replace")
    except Exception:
        return None


def line_count(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def ext(path):
    base = os.path.basename(path)
    _, e = os.path.splitext(base)
    return e.lower()


def is_test(path):
    return bool(TEST_PATH_RE.search(path)) and ext(path) in CODE_EXT | {".feature"}


# ---------------------------------------------------------------- git history
def git_info(repo, max_commits):
    info = {"is_git_repo": False}
    if run_git(repo, ["rev-parse", "--is-inside-work-tree"]) is None:
        return info, []
    info["is_git_repo"] = True
    info["shallow"] = (run_git(repo, ["rev-parse", "--is-shallow-repository"]) or "").strip() == "true"
    info["branch"] = (run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "").strip()
    total = run_git(repo, ["rev-list", "--count", "HEAD"])
    info["total_commits_on_branch"] = int(total.strip()) if total and total.strip().isdigit() else 0
    branches = run_git(repo, ["for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes"]) or ""
    bl = sorted({re.sub(r"^refs/(heads|remotes/[^/]+)/", "", b.strip()) for b in branches.splitlines()
                 if b.strip() and not b.strip().endswith("/HEAD") and b.strip() not in ("refs/remotes/origin",)})
    info["branches_visible"] = bl[:40]
    info["branch_count"] = len(bl)
    info["has_develop_branch"] = any(re.search(r"(^|/)(develop|dev|development)$", b) for b in bl)
    tags = run_git(repo, ["tag", "--list"]) or ""
    info["tag_count"] = len([t for t in tags.splitlines() if t.strip()])

    sep = "\x1e"
    log = run_git(repo, [
        "log", "--no-merges", "-n", str(max_commits), "--date=short",
        "--format=" + sep + "%H%x1f%an%x1f%ad%x1f%s%x1f%b%x1f", "--numstat",
    ], timeout=120) or ""
    commits = []
    for chunk in log.split(sep):
        if not chunk.strip():
            continue
        lines = chunk.split("\n")
        parts = lines[0].split("\x1f")
        if len(parts) < 5:
            continue
        h, author, date, subject = parts[:4]
        body_lines, files = [], []
        file_stats = []
        added = deleted = 0
        for ln in lines[1:]:
            cols = ln.split("\t")
            if len(cols) == 3 and (cols[0].isdigit() or cols[0] == "-") and (cols[1].isdigit() or cols[1] == "-"):
                a, d, path = cols
                if " => " in path:  # rename: "old => new" or "dir/{old => new}"
                    path = re.sub(r"\{[^{}]* => ([^{}]*)\}", r"\1", path)
                    path = path.split(" => ")[-1]
                    path = path.replace("//", "/")
                files.append(path)
                ai_ = int(a) if a.isdigit() else 0
                di_ = int(d) if d.isdigit() else 0
                added += ai_
                deleted += di_
                file_stats.append((path, ai_, di_))
            else:
                body_lines.append(ln)
        body = "\n".join(body_lines)
        commits.append({
            "hash": h[:10], "author": author, "date": date, "subject": subject,
            "body": body, "files": files, "added": added, "deleted": deleted, "file_stats": file_stats,
        })
    merges = run_git(repo, ["log", "-n", str(max_commits), "--merges", "--format=%s"]) or ""
    info["merge_commits_in_window"] = len([m for m in merges.splitlines() if m.strip()])
    info["commits_analyzed"] = len(commits)
    if commits:
        info["newest_commit_date"] = commits[0]["date"]
        info["oldest_analyzed_commit_date"] = commits[-1]["date"]
        info["distinct_authors_in_window"] = len({c["author"] for c in commits})
    return info, commits


def churn_and_coupling(commits, existing):
    churn = Counter()
    for c in commits:
        if len(c["files"]) > 100:  # bulk changes (formatting sweeps, vendor drops)
            continue
        for f in set(c["files"]):
            churn[f] += 1
    return churn


def recent_fix_commits(commits, hot_files):
    fix_re = re.compile(r"\b(fix(e[sd])?|bug|hotfix|revert|regression|broken)\b", re.I)
    fixes = Counter()
    total_fix = 0
    for c in commits:
        if fix_re.search(c["subject"]):
            total_fix += 1
            for f in set(c["files"]):
                if f in hot_files:
                    fixes[f] += 1
    return total_fix, fixes


def delivery_stats(commits, info):
    if not commits:
        return {"commits_analyzed": 0}
    sizes = [c["added"] + c["deleted"] for c in commits]
    files_per = [len(c["files"]) for c in commits]
    n = len(commits)
    pr_squash = sum(1 for c in commits if re.search(r"\(#\d+\)\s*$", c["subject"]))
    pr_merge = sum(1 for c in commits if re.search(r"^Merge pull request #\d+", c["subject"]))
    merges = info.get("merge_commits_in_window", 0)
    reviewed = sum(1 for c in commits if re.search(r"^(Reviewed-by|Acked-by):", c["body"], re.M))
    coauth = sum(1 for c in commits if re.search(r"^Co-authored-by:", c["body"], re.M))
    vague_re = re.compile(r"^(wip|fix|fixes|update|updates|changes|misc|stuff|\.+|test|asdf|minor|small fix|cleanup)\.?$", re.I)
    vague = sum(1 for c in commits if vague_re.match(c["subject"].strip()))
    conventional = sum(1 for c in commits if re.match(r"^(feat|fix|chore|docs|refactor|test|ci|build|perf|style)(\(.+\))?!?:", c["subject"]))
    direct_default = None
    return {
        "commits_analyzed": n,
        "median_lines_changed_per_commit": statistics.median(sizes),
        "p90_lines_changed_per_commit": sorted(sizes)[int(0.9 * (n - 1))],
        "share_commits_over_500_lines": round(sum(1 for s in sizes if s > 500) / n, 3),
        "share_commits_over_1000_lines": round(sum(1 for s in sizes if s > 1000) / n, 3),
        "median_files_per_commit": statistics.median(files_per),
        "squash_merge_pr_commits": pr_squash,
        "merge_pull_request_commits": merges if merges else pr_merge,
        "share_commits_linked_to_pr": round(min(1.0, (pr_squash + max(merges, pr_merge)) / n), 3),
        "commits_with_reviewed_by_trailer": reviewed,
        "commits_with_co_authored_by": coauth,
        "share_vague_commit_messages": round(vague / n, 3),
        "share_conventional_commit_messages": round(conventional / n, 3),
        "branches_visible": info.get("branches_visible", []),
        "has_develop_branch": info.get("has_develop_branch", False),
    }


# ---------------------------------------------------------------- secrets
SECRET_FILE_RE = re.compile(
    r"(^|/)(\.env(\..+)?|.*\.pem|.*\.p12|.*\.pfx|id_rsa|id_dsa|id_ecdsa|id_ed25519|"
    r"credentials(\.json)?|service[-_]account.*\.json|.*\.keystore|secrets?\.(ya?ml|json|toml))$",
    re.IGNORECASE,
)
SAFE_ENV_RE = re.compile(r"\.env\.(example|sample|template|defaults?|test|ci)$", re.I)
SECRET_PATTERNS = [
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe live secret key", re.compile(r"\bsk_live_[0-9a-zA-Z]{16,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[0-9A-Za-z]{36,}|github_pat_[0-9A-Za-z_]{30,})\b")),
    ("Private key block", re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("OpenAI/Anthropic-style key", re.compile(r"(?<![A-Za-z0-9_\-])sk-(ant-)?[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9_\-])")),
    ("Generic assigned secret", re.compile(
        r"(?i)\b(password|passwd|secret|api[_\-]?key|access[_\-]?token|auth[_\-]?token)\b\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]")),
]
PLACEHOLDER_RE = re.compile(
    r"(?i)(example|sample|placeholder|dummy|changeme|your[_\-]|xxxx|<[^>]+>|\$\{|\{\{|process\.env|os\.environ|test|fake|redacted|\*\*\*)"
)
SECRET_SCAN_SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".pdf", ".zip", ".lock", ".svg", ".map"}


def scan_secrets(repo, files):
    findings = []
    for f in files:
        base = os.path.basename(f)
        if SECRET_FILE_RE.search(f) and not SAFE_ENV_RE.search(base) and not is_test(f):
            findings.append({"path": f, "line": None, "kind": "sensitive file committed", "in_test_file": False})
        if ext(f) in SECRET_SCAN_SKIP_EXT or base.endswith(".lock") or GENERATED_RE.search(f):
            continue
        text = read_text(repo, f)
        if text is None:
            continue
        for i, ln in enumerate(text.splitlines(), 1):
            if len(ln) > 2000:
                continue
            for kind, rx in SECRET_PATTERNS:
                m = rx.search(ln)
                if not m:
                    continue
                if kind == "Generic assigned secret" and PLACEHOLDER_RE.search(m.group(2)):
                    continue
                if kind == "Private key block" and is_test(f) and "TEST" in ln.upper():
                    continue
                findings.append({"path": f, "line": i, "kind": kind, "in_test_file": is_test(f)})
                break
        if len(findings) > 200:
            break
    return findings[:200]


# ---------------------------------------------------------------- main
def exists_any(files_set, candidates):
    return [c for c in candidates if c in files_set]


def _collect_raw(repo, max_commits):
    repo = os.path.abspath(repo)
    files, listing = list_files(repo)
    files = [f for f in files if not is_skipped(f)]
    fset = set(files)
    lower_map = {f.lower(): f for f in files}

    info, commits = git_info(repo, max_commits)

    # file sizes
    _hist_paths = set(p for c in commits for p in c["files"])
    generated, generated_report = detect_generated(repo, files, _hist_paths)
    generated_set = set(generated)

    sizes = {}
    texts = {}
    sizes_all = {}
    for f in files:
        if ext(f) in CODE_EXT and not GENERATED_RE.search(f):
            if f in generated_set:
                t0 = read_text(repo, f)
                if t0 is not None:
                    sizes_all[f] = line_count(t0)
                continue
            t = read_text(repo, f)
            if t is not None:
                texts[f] = t
                sizes[f] = line_count(t)
                sizes_all[f] = sizes[f]

    test_files = [f for f in files if is_test(f)]
    src_files = [f for f in sizes if not is_test(f)]
    src_loc = sum(sizes[f] for f in src_files)
    test_loc = sum(sizes[f] for f in test_files if f in sizes)

    ci_files = [f for f in files if re.match(
        r"^(\.github/workflows/.+\.ya?ml|\.gitlab-ci\.yml|\.circleci/config\.yml|azure-pipelines\.yml|"
        r"Jenkinsfile|bitbucket-pipelines\.yml|\.travis\.yml|\.buildkite/.+|cloudbuild\.ya?ml|appveyor\.yml)$", f)]
    ci_runs_tests = []
    for f in ci_files:
        t = read_text(repo, f) or ""
        if re.search(r"(?i)\b(test|pytest|jest|vitest|rspec|phpunit|go test|cargo test|mocha|playwright|cypress)\b", t):
            ci_runs_tests.append(f)

    test_cmds = {}
    pkg = read_text(repo, "package.json") if "package.json" in fset else None
    pkg_json = None
    if pkg:
        try:
            pkg_json = json.loads(pkg)
            test_cmds["package.json:scripts.test"] = (pkg_json.get("scripts") or {}).get("test")
        except Exception:
            pkg_json = None
    for mf, pat in [("Makefile", r"(?m)^test\s*:"), ("pyproject.toml", r"\[tool\.pytest"),
                    ("pytest.ini", r"."), ("Cargo.toml", r"."), ("go.mod", r"."),
                    ("Gemfile", r"(?i)rspec|minitest"), ("composer.json", r"(?i)phpunit|pest")]:
        if mf in fset:
            t = read_text(repo, mf) or ""
            if re.search(pat, t):
                test_cmds[mf] = "test configuration present"

    # hotspots
    churn = churn_and_coupling(commits, fset)
    churn = Counter({f: n for f, n in churn.items() if f not in generated_set})
    code_churn = {f: n for f, n in churn.items() if f in sizes and not is_test(f) and not NON_PRODUCT_RE.search(f)}
    total_fix, _ = recent_fix_commits(commits, set())
    fix_re = re.compile(r"\b(fix(e[sd])?|bug|hotfix|revert|regression|broken)\b", re.I)
    fix_touch = Counter()
    for c in commits:
        if fix_re.search(c["subject"]):
            for f in set(c["files"]):
                fix_touch[f] += 1
    max_churn = max(code_churn.values()) if code_churn else 1
    max_size = max((sizes[f] for f in src_files), default=1) or 1
    scored = []
    for f in src_files:
        if NON_PRODUCT_RE.search(f):
            continue
        ch = code_churn.get(f, 0)
        fx = fix_touch.get(f, 0)
        score = 0.5 * ch / max_churn + 0.3 * sizes[f] / max_size + 0.2 * (fx / max(1, ch)) if ch else 0.3 * sizes[f] / max_size
        scored.append((round(score, 3), f, ch, sizes[f], fx))
    scored.sort(reverse=True)
    hotspots = [{
        "path": f, "risk_score": s, "changes_in_window": ch, "lines": ln,
        "fix_commits_touching": fx,
    } for s, f, ch, ln, fx in scored[:15]]

    # docs
    def find_root(names):
        return [lower_map[n.lower()] for n in names if n.lower() in lower_map and "/" not in lower_map[n.lower()]]
    readmes = [f for f in files if re.match(r"(?i)^readme(\.[a-z]+)?$", f)]
    readme_info = []
    for r in readmes:
        t = read_text(repo, r) or ""
        readme_info.append({
            "path": r, "lines": line_count(t),
            "mentions_setup_or_install": bool(re.search(r"(?i)install|setup|getting started|quick ?start", t)),
            "mentions_tests": bool(re.search(r"(?i)\btest", t)),
            "mentions_architecture": bool(re.search(r"(?i)architect|structure|design|overview", t)),
        })
    docs_dirs = sorted({f.split("/")[0] for f in files if re.match(r"(?i)^(docs?|documentation|wiki)/", f)})
    adr = [f for f in files if re.search(r"(?i)(^|/)(docs?/)?(adr|adrs|decisions|architecture)(/|$)|(^|/)adr[-_]", f)
           and f.lower().endswith((".md", ".mdx", ".rst", ".adoc", ".txt"))]
    arch_docs = [f for f in files if re.search(r"(?i)(^|/)(architecture|design|system[-_]overview)[^/]*\.md$", f)]
    pr_templates = [f for f in files if re.search(r"(?i)pull_request_template(\.md)?$|PULL_REQUEST_TEMPLATE/", f)]
    issue_templates = [f for f in files if re.search(r"(?i)ISSUE_TEMPLATE", f)]
    contributing = [f for f in files if re.match(r"(?i)^((docs?/)?|\.github/)contributing(\.[a-z]+)?$", f)]
    changelog = find_root(["CHANGELOG.md", "CHANGES.md", "HISTORY.md"])
    md_files = [f for f in files if f.lower().endswith((".md", ".mdx", ".rst"))]

    # AI setup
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
            entries.append({
                "path": p, "lines": line_count(t),
                "mentions_tests_or_commands": bool(re.search(r"(?i)\b(test|build|lint|run|npm|pnpm|yarn|pytest|make)\b", t)),
                "mentions_architecture_or_structure": bool(re.search(r"(?i)architect|structure|folder|director|module|convention", t)),
            })
        ai_setup[k] = entries

    # code health
    lint_cfg = [f for f in files if re.search(
        r"(^|/)(\.eslintrc(\..+)?|eslint\.config\.[cm]?[jt]s|biome\.jsonc?|\.rubocop\.yml|ruff\.toml|\.ruff\.toml|"
        r"\.pylintrc|setup\.cfg|\.golangci\.ya?ml|\.flake8|clippy\.toml|\.swiftlint\.yml|phpstan\.neon(\.dist)?|"
        r"\.stylelintrc(\..+)?|deno\.jsonc?)$", f)]
    if "pyproject.toml" in fset and re.search(r"\[tool\.(ruff|pylint|flake8|black)", read_text(repo, "pyproject.toml") or ""):
        lint_cfg.append("pyproject.toml")
    if pkg_json and any(k in pkg_json for k in ("eslintConfig",)):
        lint_cfg.append("package.json:eslintConfig")
    fmt_cfg = [f for f in files if re.search(
        r"(^|/)(\.prettierrc(\..+)?|prettier\.config\.[cm]?js|\.editorconfig|biome\.jsonc?|\.rustfmt\.toml|"
        r"rustfmt\.toml|\.clang-format|\.scalafmt\.conf|\.rubocop\.yml|ruff\.toml)$", f)]
    if pkg_json and "prettier" in pkg_json:
        fmt_cfg.append("package.json:prettier")
    if "pyproject.toml" in fset and re.search(r"\[tool\.black", read_text(repo, "pyproject.toml") or ""):
        fmt_cfg.append("pyproject.toml:black")
    scripts = (pkg_json.get("scripts") or {}) if pkg_json else {}
    lint_scripts = {k: v for k, v in scripts.items() if re.search(r"(^|:)(lint|check)", k) and isinstance(v, str)}
    fmt_scripts = {k: v for k, v in scripts.items() if "format" in k or k == "fmt"}
    lint_tools_re = re.compile(r"(?i)\b(eslint|biome|oxlint|vp (lint|check)|ruff|pylint|flake8|rubocop|golangci|standard|xo|deno lint)\b")
    fmt_tools_re = re.compile(r"(?i)\b(prettier|biome|oxfmt|vp (fmt|check)|black|ruff format|gofmt|rustfmt|rubocop)\b")
    lint_via_scripts = [k + ": " + v[:80] for k, v in lint_scripts.items() if lint_tools_re.search(v)]
    fmt_via_scripts = [k + ": " + (v[:80] if isinstance(v, str) else "") for k, v in fmt_scripts.items()
                       if isinstance(v, str) and fmt_tools_re.search(v)]
    lint_cfg += ["package.json scripts." + x for x in lint_via_scripts]
    fmt_cfg += ["package.json scripts." + x for x in fmt_via_scripts]
    typed = [f for f in files if re.search(r"(^|/)(tsconfig(\..+)?\.json|mypy\.ini|pyrightconfig\.json|\.pyre_configuration)$", f)]
    type_signals = []
    if "pyproject.toml" in fset and re.search(r"\[tool\.(mypy|pyright)", read_text(repo, "pyproject.toml") or ""):
        type_signals.append("pyproject.toml type checker config")
    lockfiles = [f for f in files if re.search(
        r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|poetry\.lock|uv\.lock|Pipfile\.lock|"
        r"requirements\.txt|Gemfile\.lock|Cargo\.lock|go\.sum|composer\.lock|pubspec\.lock)$", f)]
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
    secrets = scan_secrets(repo, files)

    # ---- evolvability / fitness functions: automated checks that guard structure and quality
    ff = {}
    boundary_files = [f for f in files if re.search(
        r"(^|/)(\.dependency-cruiser\.[cm]?js|dependency-cruiser\.config\.[cm]?js|\.dependency-cruiser\.json|"
        r"\.importlinter|importlinter(\.ini|\.cfg)?|\.madgerc|archunit.*|deptrac\.ya?ml|\.layers|"
        r"packwerk\.yml|\.packwerk\.yml|\.eslintrc-boundaries.*)$", f)]
    eslint_texts = [(f, read_text(repo, f) or "") for f in lint_cfg if not f.startswith("package.json")]
    for f, t in eslint_texts:
        if re.search(r"boundaries|import/no-cycle|no-restricted-imports|dependency-cruiser", t):
            boundary_files.append(f + " (boundary or cycle rules)")
    if "pyproject.toml" in fset and re.search(r"\[tool\.importlinter|\[importlinter", read_text(repo, "pyproject.toml") or ""):
        boundary_files.append("pyproject.toml (import-linter)")
    dep_all = {}
    if pkg_json:
        for k in ("dependencies", "devDependencies"):
            dep_all.update(pkg_json.get(k) or {})
    boundary_tools = [d for d in dep_all if re.search(r"(?i)dependency-cruiser|madge|eslint-plugin-boundaries|eslint-plugin-import|archunit|deptrac", d)]
    all_scripts_text = " ".join(v for v in scripts.values() if isinstance(v, str))
    if re.search(r"(?i)madge|dependency-cruiser|lint:cycles|check-cycles", all_scripts_text):
        boundary_files.append("package.json scripts (cycle/boundary check)")
    ff["architecture_boundary_or_cycle_checks"] = sorted(set(boundary_files + boundary_tools))

    coverage_signals = []
    dep_all_early = {}
    if pkg_json:
        for k in ("dependencies", "devDependencies"):
            dep_all_early.update(pkg_json.get(k) or {})
    for f in files:
        if re.search(r"(^|/)(\.coveragerc|codecov\.ya?ml|\.codecov\.ya?ml|coveralls|nyc\.config\.[cm]?js|\.nycrc(\.json)?|jest\.config\.[cm]?[jt]s|vitest\.config\.[cm]?[jt]s|vite\.config\.[cm]?[jt]s)$", f):
            t = read_text(repo, f) or ""
            if re.search(r"(?i)threshold|coverage", t):
                coverage_signals.append(f + (" (thresholds set)" if re.search(r"(?i)threshold", t) else ""))
    if pkg_json and ("jest" in pkg_json or "nyc" in pkg_json):
        coverage_signals.append("package.json jest/nyc config")
    if "pyproject.toml" in fset and "[tool.coverage" in (read_text(repo, "pyproject.toml") or ""):
        coverage_signals.append("pyproject.toml coverage config")
    if "nyc" in dep_all_early or any("nyc" in v for v in scripts.values() if isinstance(v, str)):
        coverage_signals.append("nyc coverage in dependencies/scripts")
    ff["coverage_measurement"] = sorted(set(coverage_signals))

    ci_text = "\n".join((read_text(repo, f) or "") for f in ci_files)
    ci_script_text = ""
    for name, cmd in scripts.items():
        if isinstance(cmd, str) and re.search(r"(run|yarn|pnpm|bun|npm)\s+" + re.escape(name) + r"\b", ci_text):
            ci_script_text += "\n" + name + ": " + cmd
    ci_all = ci_text + ci_script_text
    ff["ci_runs_lint"] = bool(re.search(r"(?i)\b(lint|eslint|biome|oxlint|ruff|rubocop|golangci|flake8|vp check)\b", ci_all))
    ff["ci_invoked_package_scripts"] = ci_script_text.strip().split("\n") if ci_script_text.strip() else []
    ff["ci_runs_type_check"] = bool(re.search(r"(?i)\b(tsc|type-?check|typecheck|mypy|pyright|tsgo)\b", ci_all))
    ff["ci_measures_coverage"] = bool(re.search(r"(?i)coverage|codecov|coveralls|\bnyc\b", ci_all))
    if ff["ci_measures_coverage"] and not ff["coverage_measurement"]:
        ff["coverage_measurement"] = ["CI measures coverage"]
    ff["ci_runs_security_or_dependency_scan"] = bool(re.search(r"(?i)codeql|snyk|trivy|npm audit|pip-audit|govulncheck|osv|semgrep|dependency-review", ci_text))
    hooks = [f for f in files if f.startswith(".husky/") or re.match(r"^(\.pre-commit-config\.ya?ml|lefthook\.ya?ml|\.lefthook\.ya?ml|\.githooks/.+)$", f)]
    if pkg_json and ("lint-staged" in pkg_json or "husky" in dep_all or "lint-staged" in dep_all):
        hooks.append("package.json husky/lint-staged")
    ff["pre_commit_hooks"] = sorted(set(hooks))
    ff["security_scan_config"] = [f for f in files if re.search(r"(^|/)(\.github/workflows/codeql.*|\.semgrep.*|\.snyk|osv-scanner\.toml|\.trivyignore)$", f)]
    ff["dependency_update_bot_config"] = dependabot
    hook_texts = []
    for h in hooks:
        hp = h.split(" ")[0]
        if hp in fset:
            hook_texts.append(read_text(repo, hp) or "")
    if "package.json husky/lint-staged" in hooks:
        hook_texts.append(json.dumps(pkg_json.get("lint-staged", {})))
    ht = "\n".join(hook_texts)
    ff["hooks_run_tests_or_lint"] = bool(re.search(r"(?i)\b(test|lint|eslint|biome|tsc|typecheck|type-check|ruff|mypy|pytest|check)\b", ht))
    settings_hooks = []
    for sf in (".claude/settings.json", ".claude/settings.local.json"):
        if sf in fset:
            t = read_text(repo, sf) or ""
            if '"hooks"' in t:
                settings_hooks.append(sf + (" (Stop/PostToolUse hooks)" if re.search(r"Stop|PostToolUse", t) else ""))
    ff["agent_hooks_config"] = settings_hooks

    large = sorted(((sizes[f], f) for f in src_files), reverse=True)[:10]
    raw_src = [f for f in sizes_all if not is_test(f)]
    raw_product = [f for f in raw_src if not NON_PRODUCT_RE.search(f)]
    raw_size_summary = {
        "product_source_files_including_generated": len(raw_product),
        "files_over_500_lines_including_generated": sum(1 for f in raw_product if sizes_all[f] > 500),
        "files_over_1000_lines_including_generated": sum(1 for f in raw_product if sizes_all[f] > 1000),
    }

    langs = detect_languages(files, fset)
    makefile_targets = set()
    for mf in ("Makefile", "makefile"):
        if mf in fset:
            makefile_targets |= set(re.findall(r"(?m)^([A-Za-z0-9_./-]+)\s*:", read_text(repo, mf) or ""))
    extra = {
        "languages_detected": langs,
        "type_strictness": type_strictness(repo, files, fset, langs),
        "ci_gates": parse_ci_gates(repo, ci_files),
        "agent_instructions": agent_instruction_analysis(
            repo, files, fset, set(scripts.keys()) | ({"test"} if any(l in langs for l in ("go", "rust")) else set()),
            makefile_targets),
    }

    traced = trace_architecture_checks(repo, files, fset, ci_files)
    ff["agent_hooks"] = agent_hooks_detail(repo, files, fset)
    ff["agent_hooks_config"] = [h["file"] + (" (" + ", ".join(h["events"]) + ")" if h["events"] else "") for h in ff["agent_hooks"]["agent_hooks_found"]]
    ff_ci = dict(ff)
    ff_ci["_ci_files"] = ci_files
    ff_ci["_traced"] = traced
    method = {
        "agent_harness": harness_signals(repo, files, fset),
        "environment": environment_signals(repo, files, fset),
        "boundary_policy": boundary_policy_signals(repo, files),
        "enforcement": enforcement_signals(repo, files, fset, ff_ci, scripts),
        "guard_proof": guard_proof_signals(repo, files),
        "context_size": context_size_signals(files, sizes, src_files),
    }

    return {
        "helper_version": VERSION,
        "repo_path": repo,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "read_only_note": "This helper only reads files and git history. It does not modify files, run project code, or use the network.",
        "file_listing_method": listing,
        "files_total": len(files),
        "git": info,
        "tests": {
            "test_files": len(test_files),
            "test_file_examples": test_files[:15],
            "source_code_files": len(src_files),
            "source_lines": src_loc,
            "test_lines": test_loc,
            "test_to_source_line_ratio": round(test_loc / src_loc, 3) if src_loc else None,
            "test_to_source_file_ratio": round(len(test_files) / len(src_files), 3) if src_files else None,
            "ci_config_files": ci_files,
            "ci_files_mentioning_tests": ci_runs_tests,
            "test_commands_or_config": test_cmds,
        },
        "hotspots": {
            "history_window_commits": len(commits),
            "fix_like_commits_in_window": total_fix,
            "share_fix_like_commits": round(total_fix / len(commits), 3) if commits else None,
            "top_risk_files": hotspots,
            "largest_source_files": [{"path": f, "lines": n} for n, f in large],
            "files_over_500_lines": sum(1 for f in src_files if sizes[f] > 500),
            "files_over_1000_lines": sum(1 for f in src_files if sizes[f] > 1000),
            "most_changed_files": [dict({"path": f, "changes": n}, **({} if f in fset else {"deleted_since": True}))
                                      for f, n in sorted(churn.items(), key=lambda kv: (-kv[1], kv[0]))[:15]],
        },
        "docs": {
            "readme": readme_info,
            "docs_directories": docs_dirs,
            "adr_or_decision_files": adr[:20],
            "architecture_docs": arch_docs[:20],
            "pr_templates": pr_templates,
            "issue_templates": issue_templates[:10],
            "contributing": sorted(set(contributing)),
            "changelog": changelog,
            "markdown_files_total": len(md_files),
        },
        "ai_setup": ai_setup,
        "evolvability_fitness_functions": ff,
        "code_health": {
            "lint_config": sorted(set(lint_cfg)),
            "format_config": sorted(set(fmt_cfg)),
            "type_check_config": sorted(set(typed)) + type_signals,
            "lockfiles": lockfiles,
            "lockfile_last_commit": lock_age,
            "dependency_update_bot_config": dependabot,
            "package_json": dep_counts,
            "possible_committed_secrets": secrets,
            "secrets_note": "Paths and line numbers only. Values are never printed. Review manually; some hits may be false positives.",
        },
        "delivery": dict(delivery_stats(commits, info), **({"source_only": source_only_commit_stats(commits, generated_set)} if commits else {})),
        "generated_files": generated_report,
        "agent_constraints": extra,
        "method": method,
    }




# ================================================================ agent constraints
# Everything below is deterministic: the same repo state gives the same JSON and scores.

def detect_languages(files, fset):
    langs = []
    if "package.json" in fset or any(ext(f) in {".ts", ".tsx", ".js", ".jsx"} for f in files):
        langs.append("javascript/typescript")
    if "pyproject.toml" in fset or "setup.py" in fset or "requirements.txt" in fset or any(f.endswith(".py") for f in files):
        langs.append("python")
    if "go.mod" in fset:
        langs.append("go")
    if "Cargo.toml" in fset:
        langs.append("rust")
    if "Gemfile" in fset:
        langs.append("ruby")
    if any(f.endswith((".java", ".kt")) for f in files):
        langs.append("jvm")
    if any(f.endswith(".csproj") for f in files):
        langs.append("dotnet")
    if "composer.json" in fset:
        langs.append("php")
    return langs


def type_strictness(repo, files, fset, langs):
    res = {"typed_language_or_config": False, "strict": None, "evidence": []}
    tscs = [f for f in files if os.path.basename(f).startswith("tsconfig") and f.endswith(".json") and "/" not in f] or \
           [f for f in files if os.path.basename(f).startswith("tsconfig") and f.endswith(".json")][:3]
    if tscs:
        res["typed_language_or_config"] = True
        strict_found = False
        for f in tscs[:4]:
            t = read_text(repo, f) or ""
            t2 = re.sub(r"//.*", "", t)
            if re.search(r'"strict"\s*:\s*true', t2):
                strict_found = True
                res["evidence"].append(f + ': "strict": true')
            elif re.search(r'"extends"\s*:\s*"[^"]*strict', t2):
                strict_found = True
                res["evidence"].append(f + ": extends a strict base config")
            else:
                res["evidence"].append(f + ": no explicit strict setting")
        res["strict"] = strict_found
    if "mypy.ini" in fset or "pyrightconfig.json" in fset or ("pyproject.toml" in fset and re.search(
            r"\[tool\.(mypy|pyright)", read_text(repo, "pyproject.toml") or "")):
        res["typed_language_or_config"] = True
        txt = " ".join((read_text(repo, f) or "") for f in ["mypy.ini", "pyrightconfig.json", "pyproject.toml"] if f in fset)
        st = bool(re.search(r"(?i)strict\s*=\s*(true|1)|typeCheckingMode\s*=\s*[\"']strict", txt))
        res["strict"] = bool(res["strict"]) or st
        res["evidence"].append("python type checker config" + (" (strict)" if st else ""))
    if "go" in langs or "rust" in langs:
        res["typed_language_or_config"] = True
        res["strict"] = True if res["strict"] is None else res["strict"]
        res["evidence"].append("statically typed language (" + ", ".join(l for l in langs if l in ("go", "rust")) + ")")
    if "jvm" in langs or "dotnet" in langs:
        res["typed_language_or_config"] = True
        res["evidence"].append("statically typed language")
    return res


def parse_ci_gates(repo, ci_files):
    gates = {"ci_files": ci_files, "runs_on_pull_request": False, "continue_on_error": [],
             "allow_failure": [], "skip_markers": [], "pull_request_target": False}
    for f in ci_files:
        t = read_text(repo, f) or ""
        if f.startswith(".github/"):
            if re.search(r"(?m)^\s*pull_request\s*:", t) or re.search(r"(?m)^on\s*:\s*(\[[^\]]*pull_request|pull_request\s*$)", t) \
                    or re.search(r"(?m)^\s*-\s*pull_request\s*$", t):
                gates["runs_on_pull_request"] = True
            if "pull_request_target" in t:
                gates["pull_request_target"] = True
        elif re.search(r"(?i)pull_request|merge_request", t) or f in (".gitlab-ci.yml", "Jenkinsfile"):
            gates["runs_on_pull_request"] = True
        for i, ln in enumerate(t.splitlines(), 1):
            if re.search(r"continue-on-error\s*:\s*true", ln):
                gates["continue_on_error"].append("%s:%d" % (f, i))
            if re.search(r"allow_failure\s*:\s*true", ln):
                gates["allow_failure"].append("%s:%d" % (f, i))
            if re.search(r"\|\|\s*true|--passWithNoTests", ln) and re.search(r"(?i)test|lint|check|tsc", ln):
                gates["skip_markers"].append("%s:%d" % (f, i))
    gate_soft, info_soft = classify_allow_failure(repo, ci_files)
    gates["allowed_to_fail_gate_steps"] = gate_soft
    gates["allowed_to_fail_informational_steps"] = info_soft
    return gates


BT = chr(96)
CMD_TOKEN_RE = re.compile(
    r"(BTBTBT)([^BT]+?)(BTBTBT)|BT([^BT\n]+)BT|(?:^|\n)\s*(?:\$\s*)?((?:npm|pnpm|yarn|bun|npx|pytest|python3? -m pytest|go test|cargo (?:test|clippy|fmt)|make|ruff|mypy|eslint|tsc|deno|bundle exec|mvn|gradle|\./gradlew|dotnet)\b[^\n]*)".replace("BT", BT),
)


def agent_instruction_analysis(repo, files, fset, pkg_scripts, makefile_targets):
    paths = [f for f in files if os.path.basename(f) in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules")
             or f == ".github/copilot-instructions.md" or f.startswith(".cursor/rules/")
             or f.startswith(".github/instructions/") or (f.startswith(".claude/") and f.endswith(".md"))]
    out = {"files": [], "commands_referenced": [], "commands_missing_in_repo": [], "mentions_boundaries": False,
           "mentions_tests_must_pass": False}
    known_bins = {"pytest", "go", "cargo", "make", "ruff", "mypy", "eslint", "tsc", "deno", "npx", "mvn", "gradle",
                  "./gradlew", "bundle", "dotnet", "python", "python3", "black", "prettier", "biome", "pnpm", "npm", "yarn", "bun"}
    for p in sorted(paths):
        t = read_text(repo, p) or ""
        entry = {"path": p, "lines": line_count(t), "commands": []}
        for m in CMD_TOKEN_RE.finditer(t):
            cmd = (m.group(2) or m.group(4) or m.group(5) or "").strip()
            if not cmd or len(cmd) > 160:
                continue
            first = cmd.split()[0] if cmd.split() else ""
            if first not in known_bins and not first.startswith("./"):
                continue
            entry["commands"].append(cmd)
        entry["commands"] = sorted(set(entry["commands"]))[:30]
        entry["mentions_boundaries"] = bool(re.search(
            r"(?i)\b(do not|don't|never|must not|avoid|only modify|without asking|boundaries|forbidden|off[- ]limits)\b", t))
        entry["mentions_tests_must_pass"] = bool(re.search(
            r"(?i)(tests?|lint|type[- ]?check|checks?)\b[^.\n]{0,60}\b(must|should|need to|have to)\b[^.\n]{0,30}\bpass|"
            r"\brun\b[^.\n]{0,40}\b(tests?|lint|type[- ]?check)|before (committing|finishing|marking)", t))
        out["mentions_boundaries"] = out["mentions_boundaries"] or entry["mentions_boundaries"]
        out["mentions_tests_must_pass"] = out["mentions_tests_must_pass"] or entry["mentions_tests_must_pass"]
        out["files"].append(entry)
        for cmd in entry["commands"]:
            status = "unknown"
            parts = cmd.split()
            script = None
            if parts[0] in ("npm", "pnpm", "yarn", "bun"):
                rest = parts[1:]
                if rest and rest[0] in ("run", "run-script"):
                    rest = rest[1:]
                if rest and rest[0] in ("test", "t"):
                    script = "test"
                elif rest and rest[0] not in ("install", "i", "ci", "add", "exec", "dlx", "x"):
                    script = rest[0]
                if script is not None:
                    if "package.json" not in fset:
                        status = "missing"
                    else:
                        status = "exists" if script in pkg_scripts else "missing"
            elif parts[0] == "make" and len(parts) > 1 and not parts[1].startswith("-"):
                status = "exists" if parts[1] in makefile_targets else "missing"
            elif parts[0].startswith("./"):
                status = "exists" if parts[0][2:] in fset else "missing"
            rec = {"command": cmd, "in_file": p, "status": status}
            out["commands_referenced"].append(rec)
            if status == "missing":
                out["commands_missing_in_repo"].append(rec)
    return out


def score_constraints(d, extra):
    """Score 7 areas, 0-3 each, from measured signals. Returns scores, evidence and gaps."""
    areas = []

    def area(key, name, checks, gap_templates):
        pts = sum(p for p, ok, _ in checks if ok)
        score = 3 if pts >= 3 else pts
        areas.append({
            "key": key, "name": name, "score": score, "max": 3,
            "checks": [{"points": p, "met": bool(ok), "evidence": ev} for p, ok, ev in checks],
            "gaps": [g for ok, g in gap_templates if not ok],
        })

    T = d["tests"]; FF = d["evolvability_fitness_functions"]; H = d["code_health"]; DL = d["delivery"]
    DOC = d["docs"]; ci = extra["ci_gates"]; ai = extra["agent_instructions"]; ts = extra["type_strictness"]

    has_tests = T["test_files"] > 0
    ratio = T["test_to_source_line_ratio"] or 0
    has_cmd = any(v for v in T["test_commands_or_config"].values())
    ci_tests = bool(T["ci_files_mentioning_tests"])
    area("tests", "Tests an agent can run and must pass", [
        (1, has_tests, "test files found: %d" % T["test_files"]),
        (1, has_cmd, "test command/config: %s" % (json.dumps(T["test_commands_or_config"]) if T["test_commands_or_config"] else "none found")),
        (1, ci_tests, "CI files that mention tests: %s" % (", ".join(T["ci_files_mentioning_tests"]) or "none")),
        (1, ratio >= 0.5, "test-to-source line ratio: %s" % T["test_to_source_line_ratio"]),
    ], [
        (has_tests, "The agent can change behaviour and no automated test exists to catch a regression."),
        (has_cmd, "There is no single documented test command, so the agent cannot reliably check its own work."),
        (ci_tests, "The agent can open a change that breaks existing behaviour and CI would not catch it."),
        (ratio >= 0.5, "Tests are thin relative to the code (ratio %s), so many agent edits land where nothing verifies them." % T["test_to_source_line_ratio"]),
    ])

    bounds = FF["architecture_boundary_or_cycle_checks"]
    typed = ts["typed_language_or_config"]
    cov = FF["coverage_measurement"]
    area("architecture_fitness", "Architecture fitness functions and boundaries", [
        (2, bool(bounds), "boundary/cycle checks: %s" % (", ".join(bounds) or "none found")),
        (1, typed, "type checking available as a sensor: %s" % (", ".join(ts["evidence"]) or "no")),
        (1, bool(cov), "coverage measurement: %s" % (", ".join(cov) or "none found")),
    ], [
        (bool(bounds), "The agent can add imports across layers or create circular dependencies and nothing catches it."),
        (typed, "Without type checking, whole classes of agent mistakes (wrong shapes, missing fields) are left to human review."),
        (bool(cov), "Nothing measures whether agent changes leave code untested."),
    ])

    lint = H["lint_config"]; fmt = H["format_config"]
    area("static_checks", "Linters, formatters and strict type checks", [
        (1, bool(lint), "lint config/scripts: %s" % (", ".join(lint) or "none found")),
        (1, bool(fmt), "format config/scripts: %s" % (", ".join(fmt) or "none found")),
        (1, bool(FF["ci_runs_lint"]), "CI runs lint: %s" % FF["ci_runs_lint"]),
        (1, ts["strict"] is True, "strict typing: %s" % ts["strict"]),
    ], [
        (bool(lint), "The agent can introduce known-bad patterns and no linter flags them."),
        (bool(fmt), "No formatter is configured, so style drift from agent edits is left to reviewers."),
        (bool(FF["ci_runs_lint"]), "Lint failures from agent changes are not checked in CI."),
        (ts["strict"] is True, "Type checking is missing or not strict, so type errors from agent edits may slip through."),
    ])

    hooks = FF["pre_commit_hooks"]
    has_ci = bool(ci["ci_files"])
    soft = [e["location"] + (" (" + e["step"] + ")" if e.get("step") else "") for e in ci.get("allowed_to_fail_gate_steps", [])]
    area("gates", "Pre-commit hooks and CI gates", [
        (1, has_ci, "CI config: %s" % (", ".join(ci["ci_files"]) or "none found")),
        (1, ci["runs_on_pull_request"], "CI runs on pull requests: %s" % ci["runs_on_pull_request"]),
        (1, bool(hooks) or bool(FF["agent_hooks_config"]), "git hooks: %s; agent hooks: %s" % (", ".join(hooks) or "none found", ", ".join(FF["agent_hooks_config"]) or "none found")),
        (1, has_ci and not soft, "steps that don't fail the build (continue-on-error / allow_failure / || true): %s" % (", ".join(soft) or "none")),
    ], [
        (has_ci, "There is no CI, so nothing automatically verifies agent changes before they merge."),
        (ci["runs_on_pull_request"], "CI does not appear to run on pull requests, so agent branches may merge unchecked."),
        (bool(hooks) or bool(FF["agent_hooks_config"]), "Nothing checks the agent's changes locally before they are committed or before the agent finishes."),
        (has_ci and not soft, "Some CI checks are allowed to fail, so they cannot stop a bad agent change."),
    ])
    areas[-1]["not_measured"] = ["Whether branch protection requires CI to pass before merge (a GitHub/GitLab setting, not stored in the repo)."]
    

    has_aif = bool(ai["files"])
    cmds_ok = has_aif and bool(ai["commands_referenced"])
    no_missing = not ai["commands_missing_in_repo"]
    area("agent_instructions", "Agent instruction files", [
        (1, has_aif, "instruction files: %s" % (", ".join(f["path"] for f in ai["files"]) or "none found")),
        (1, cmds_ok, "commands referenced: %d (%s)" % (len(ai["commands_referenced"]), "; ".join("%s [%s]" % (c["command"], c["status"]) for c in ai["commands_referenced"][:8]) or "none")),
        (0, cmds_ok and no_missing, "commands named in instructions but missing in repo: %s" % ("; ".join("%s (%s)" % (c["command"], c["in_file"]) for c in ai["commands_missing_in_repo"]) or "none")),
        (1, ai["mentions_tests_must_pass"], "instructions say to run checks/tests: %s" % ai["mentions_tests_must_pass"]),
        (1, ai["mentions_boundaries"], "instructions state boundaries (do not / never / must not): %s" % ai["mentions_boundaries"]),
    ], [
        (has_aif, "The agent gets no repo-specific instructions, so it guesses the commands, conventions and limits."),
        (cmds_ok, "The instructions don't name the commands the agent should run to check its work."),
        (not ai["commands_missing_in_repo"], "The instructions name commands that don't exist in the repo, so the agent may run checks that fail or skip them."),
        (ai["mentions_tests_must_pass"], "The instructions don't tell the agent to run the checks and make them pass."),
        (ai["mentions_boundaries"], "The instructions don't say what the agent must not touch."),
    ])

    readme = DOC["readme"]
    readme_ok = bool(readme) and readme[0]["lines"] >= 30
    adr = DOC["adr_or_decision_files"] + DOC["architecture_docs"]
    specs = DOC["pr_templates"] + DOC["issue_templates"]
    docs_ok = bool(DOC["docs_directories"] or DOC["contributing"])
    area("specs_decisions", "Specs, docs and ADRs that pin intent", [
        (1, readme_ok, "README: %s" % (json.dumps(readme[0]) if readme else "none")),
        (1, bool(adr), "ADR/architecture docs: %s" % (", ".join(adr[:10]) or "none found")),
        (1, bool(specs), "PR/issue templates: %s" % (", ".join(specs[:6]) or "none found")),
        (1, docs_ok, "docs dir/contributing: %s" % (", ".join(DOC["docs_directories"] + DOC["contributing"]) or "none")),
    ], [
        (readme_ok, "There is no solid README, so the agent has little written intent to work from."),
        (bool(adr), "Architecture decisions aren't recorded, so the agent can undo them without knowing."),
        (bool(specs), "No PR or issue template pins down what a change must do and how it is verified."),
        (docs_ok, "Little supporting documentation for how the system fits together."),
    ])

    n = DL.get("commits_analyzed", 0)
    if n:
        SO = DL.get("source_only") or DL
        med = SO["median_lines_changed_per_commit"]
        big = SO["share_commits_over_500_lines"]
        pr = DL["share_commits_linked_to_pr"]
        vague = DL["share_vague_commit_messages"]
        area("change_review", "Small-change and review discipline", [
            (1, med <= 100, "median source lines changed per commit (generated files excluded): %s; raw including generated: %s" % (med, DL["median_lines_changed_per_commit"])),
            (1, big <= 0.05, "share of commits over 500 source lines (generated excluded): %s; raw including generated: %s" % (big, DL["share_commits_over_500_lines"])),
            (1, pr >= 0.5, "share of commits linked to a pull request: %s" % pr),
            (1, vague <= 0.1, "share of vague commit messages: %s" % vague),
        ], [
            (med <= 100, "Changes are large on average, so each agent change is harder to review and verify."),
            (big <= 0.05, "Very large commits happen regularly; big agent diffs are where mistakes hide."),
            (pr >= 0.5, "Many commits aren't linked to a pull request, so review of agent work may be skipped."),
            (vague <= 0.1, "Vague commit messages make it hard to trace why a change was made."),
        ])
        areas[-1]["not_measured"] = ["Whether pull requests were actually reviewed and approved (not visible in git history)."]
    else:
        areas.append({"key": "change_review", "name": "Small-change and review discipline", "score": None, "max": 3,
                      "checks": [], "gaps": [], "not_measured": ["No git history available."]})

    for a in areas:
        if a["key"] == "agent_instructions" and not ai["files"]:
            a["gaps"] = a["gaps"][:1]
    for a in areas:
        if a["key"] == "agent_instructions" and ai["commands_missing_in_repo"] and a["score"] is not None:
            a["score"] = min(a["score"], 2)
            a["cap_note"] = "Capped at 2 because the instructions name commands that don't exist in the repo."

    scored = [a for a in areas if a["score"] is not None]
    total = sum(a["score"] for a in scored)
    max_total = 3 * len(scored)
    pct = int(round(100.0 * total / max_total)) if max_total else None
    grade = None
    if pct is not None:
        grade = "A" if pct >= 85 else "B" if pct >= 70 else "C" if pct >= 55 else "D" if pct >= 40 else "F"
    gaps = []
    for a in sorted(scored, key=lambda a: a["score"]):
        for g in a["gaps"]:
            gaps.append({"area": a["name"], "gap": g})
    return {
        "areas": areas,
        "total_points": total, "max_points": max_total,
        "overall_score_out_of_100": pct, "grade": grade,
        "areas_not_measured": [a["name"] for a in areas if a["score"] is None],
        "machine_verified_summary": "Overall score is the share of measured constraint points in place: how much of an AI agent's output is checked by deterministic, automated checks rather than left to human judgment.",
        "gaps_ranked": gaps,
        "scoring_rules": "Each area scores 0-3 from fixed checks (see checks[].points). Overall = round(100 * points / max points), excluding areas marked not measured. Grades: A>=85, B>=70, C>=55, D>=40, F<40.",
    }




# ================================================================ harness method (v3)
# Headline questions, boundary/enforcement/proof signals, environment, context size.
# All deterministic. Instruction files are GUIDANCE and are never counted as enforcement.

ROLE_WORDS = {
    "spec writer": r"spec[\s_-]?writer|specification[\s_-]?writer|requirements[\s_-]?writer",
    "test planner": r"test[\s_-]?planner|test[\s_-]?plan(?:ning)?[\s_-]?agent",
    "planner": r"\bplanner\b|planning[\s_-]?agent",
    "builder": r"\bbuilder\b|implementer|coding[\s_-]?agent|developer[\s_-]?agent",
    "reviewer": r"\breviewer\b|review[\s_-]?agent|code[\s_-]?reviewer",
}
AGENT_DIR_RE = re.compile(r"(^|/)(\.claude/(agents|commands|skills)|agents?|briefs|roles|\.agents|\.codex|\.cursor/(agents|rules)|\.github/(agents|prompts))(/|$)", re.I)


def harness_signals(repo, files, fset):
    ai_files = [f for f in files if os.path.basename(f) in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules")
                or f == ".github/copilot-instructions.md" or f.startswith(".cursor/rules/")
                or f.startswith(".github/instructions/")]
    role_files = []
    roles_found = {}
    for f in files:
        if not f.lower().endswith((".md", ".mdc", ".txt", ".yaml", ".yml")):
            continue
        in_agent_dir = bool(AGENT_DIR_RE.search(f))
        name_hit = None
        for role, rx in ROLE_WORDS.items():
            if re.search(rx, os.path.basename(f), re.I) or (in_agent_dir and re.search(rx, f, re.I)):
                name_hit = role
                break
        if in_agent_dir or name_hit:
            if in_agent_dir or re.search(r"(?i)brief|agent|role|worker", f):
                role_files.append(f)
        if name_hit:
            roles_found.setdefault(name_hit, []).append(f)
    # roles named inside instruction files
    roles_in_instructions = {}
    for f in ai_files + role_files:
        t = read_text(repo, f) or ""
        for role, rx in ROLE_WORDS.items():
            if re.search(rx, t, re.I):
                roles_in_instructions.setdefault(role, []).append(f)
    subagents = [f for f in files if f.startswith(".claude/agents/")]
    briefs = sorted(set(f for f in role_files if re.search(r"(?i)brief", f)))
    return {
        "instruction_files": sorted(ai_files),
        "subagent_definitions": sorted(subagents),
        "role_or_brief_files": sorted(set(role_files))[:40],
        "brief_files": briefs[:40],
        "roles_by_file_name": {k: sorted(v)[:5] for k, v in sorted(roles_found.items())},
        "roles_named_in_instructions_or_briefs": {k: sorted(set(v))[:5] for k, v in sorted(roles_in_instructions.items())},
        "note": "Instruction and brief files are guidance. They are scored separately and never counted as enforcement.",
    }


def environment_signals(repo, files, fset):
    compose = [f for f in files if re.match(r"(?i)(^|/)(docker-)?compose(\.[a-z0-9_-]+)?\.ya?ml$", f)]
    dockerfiles = [f for f in files if re.match(r"(?i)(^|/)Dockerfile(\..+)?$|(^|/)Containerfile$", f)]
    devcontainer = [f for f in files if f.startswith(".devcontainer/") or f == ".devcontainer.json"]
    makefiles = [f for f in files if os.path.basename(f) in ("Makefile", "makefile", "justfile", "Justfile", "Taskfile.yml", "Taskfile.yaml")]
    setup_scripts = [f for f in files if re.match(r"(?i)^(scripts|bin|tools)/.*(setup|bootstrap|dev|start|init|seed)", f)
                     or re.match(r"(?i)^(setup|bootstrap|dev)\.(sh|py|js|ts)$", f)]
    seeds = [f for f in files if re.search(r"(?i)(^|/)seeds?(/|$)|(^|/)seed[._-]", f) and not re.match(r"(?i)^(tests?|spec|__tests__)/", f)]
    env_examples = [f for f in files if re.match(r"(?i)(^|/)\.env\.(example|sample|template|defaults?)$|(^|/)env\.(example|sample)$", f)]
    tool_versions = [f for f in files if os.path.basename(f) in (".nvmrc", ".tool-versions", ".python-version", "mise.toml", ".node-version", ".ruby-version")]
    readme_setup = False
    for f in files:
        if re.match(r"(?i)^readme(\.[a-z]+)?$", f):
            readme_setup = bool(re.search(r"(?i)getting started|quick ?start|installation|setup|running locally|development", read_text(repo, f) or ""))
    return {
        "compose_files": compose, "dockerfiles": dockerfiles, "devcontainer": devcontainer,
        "makefile_or_task_runner": makefiles, "setup_scripts": setup_scripts[:15], "seed_data": seeds[:15],
        "env_example": env_examples, "tool_version_files": tool_versions, "readme_has_setup_section": readme_setup,
        "note": "Presence only. Whether the environment actually starts is not measured (the audit never runs project code).",
    }


ADR_PATH_RE = re.compile(r"(?i)(^|/)(docs?/)?(adr|adrs|architecture[-_]?decisions?|decisions)(/|$)|(^|/)adr[-_]?\d")


def boundary_policy_signals(repo, files):
    adrs = sorted(f for f in files if ADR_PATH_RE.search(f) and f.lower().endswith((".md", ".rst", ".adoc", ".txt")))
    kw = {
        "boundaries_or_subsystems": r"(?i)\bboundar(y|ies)\b|\bsubsystems?\b|\bmodules? boundar",
        "ports": r"(?i)\bports?\b(?! ?\d)|\bport and adapter|\bports and adapters",
        "adapters": r"(?i)\badapters?\b",
        "dependency_injection": r"(?i)dependency injection|\binject(ed|ion)?\b",
        "dependency_direction": r"(?i)dependenc(y|ies) direction|may (only )?depend|must not depend|allowed dependenc|permitted dependenc|dependency rule",
        "consumer_owned": r"(?i)consumer[- ]owned|owned by the consumer|consumer defines",
        "capabilities": r"(?i)\bcapabilit(y|ies)\b",
        "migration_rules": r"(?i)\bmigrat(e|ed|ion)\b|\bregress(ion)?\b|\bexceptions?\b",
    }
    per_adr = []
    covered = set()
    for f in adrs[:60]:
        t = read_text(repo, f) or ""
        hits = sorted(k for k, rx in kw.items() if re.search(rx, t))
        covered.update(hits)
        per_adr.append({"path": f, "boundary_topics": hits})
    boundary_adrs = [a["path"] for a in per_adr if len(a["boundary_topics"]) >= 2]
    return {
        "adr_files": adrs[:60], "adr_count": len(adrs),
        "adrs_with_boundary_topics": per_adr,
        "boundary_related_adrs": boundary_adrs,
        "boundary_topics_covered": sorted(covered),
        "note": "Keyword signals only. Whether an ADR's boundary policy is sound is a judgment for a human reviewer.",
    }


ENFORCE_TOOLS = r"(?i)dependency-cruiser|depcruise|import-linter|lint-imports|archunit|deptrac|eslint-plugin-boundaries|boundaries/|import/no-cycle|madge .*--circular|madge.*circular|go-arch-lint|packwerk|pytestarch|tach\b"


def enforcement_signals(repo, files, fset, ff, scripts):
    cfg = list(ff.get("architecture_boundary_or_cycle_checks") or [])
    cmds = {}
    for k, v in scripts.items():
        if isinstance(v, str) and (re.search(ENFORCE_TOOLS, v) or re.search(r"(?i)arch(itecture)?[-_:]?(check|lint|test)|check[-_:]?(arch|boundaries|deps)", k)):
            cmds["package.json scripts." + k] = v[:120]
    for mf in ("Makefile", "makefile", "justfile"):
        if mf in fset:
            t = read_text(repo, mf) or ""
            for m in re.finditer(r"(?m)^([A-Za-z0-9_./-]+)\s*:[^\n]*\n((?:\t[^\n]*\n?)*)", t):
                if re.search(ENFORCE_TOOLS, m.group(2)) or re.search(r"(?i)arch|boundar", m.group(1)):
                    if re.search(ENFORCE_TOOLS, m.group(2)):
                        cmds[mf + " target " + m.group(1)] = m.group(2).strip()[:120]
    arch_scripts = [f for f in files if re.match(r"(?i)^(scripts|tools|bin|\.ci|ci)/.*(arch|boundar|fitness|deps?[-_]check).*\.(sh|py|js|ts|mjs)$", f)]
    ci_text = "\n".join((read_text(repo, f) or "") for f in ff.get("_ci_files", []))
    cmd_names = [c.split(".")[-1].replace(" target ", " ") for c in cmds]
    in_ci = bool(re.search(ENFORCE_TOOLS, ci_text)) or any(
        re.search(r"(?<![\w-])" + re.escape(n.split()[-1]) + r"(?![\w-])", ci_text) for n in cmd_names if n)
    hook_text = "\n".join((read_text(repo, h) or "") for h in (ff.get("pre_commit_hooks") or []) if h in fset)
    agent_gate_text = "\n".join((read_text(repo, h) or "") for h in (ff.get("agent_hooks_config") or []) if h.split(" ")[0] in fset)
    in_local_gate = bool(re.search(ENFORCE_TOOLS, hook_text + agent_gate_text)) or any(
        re.search(r"(?<![\w-])" + re.escape(n.split()[-1]) + r"(?![\w-])", hook_text + agent_gate_text) for n in cmd_names if n)
    traced = ff.get("_traced") or {}
    pr_hits = traced.get("architecture_checks_in_pr_ci") or []
    hook_hits = (traced.get("architecture_checks_in_git_hooks") or []) + (traced.get("architecture_checks_in_agent_hooks") or [])
    if pr_hits:
        in_ci = True
    if hook_hits:
        in_local_gate = True
    contract_files = [f for f in files if re.search(r"(?i)contract", os.path.basename(f)) and (is_test(f) or f.lower().endswith((".md", ".json", ".yaml", ".yml")))]
    contract_mentions = []
    for f in files:
        if is_test(f) and ext(f) in CODE_EXT:
            t = read_text(repo, f) or ""
            if re.search(r"(?i)contract", t) and re.search(r"(?i)\bfake\b|\bmock\b|in[- ]memory|\bstub\b", t) and re.search(r"(?i)\breal\b|\badapter", t):
                contract_mentions.append(f)
    isolation = []
    for f in files:
        if re.search(r"(?i)(vitest|jest)\.config\.|pytest\.ini|conftest\.py|pyproject\.toml|setup\.cfg", f):
            t = read_text(repo, f) or ""
            if re.search(r"(?i)pytest-socket|--disable-socket|socket|nock\.disableNetConnect|no-network|isolate", t) and re.search(r"(?i)socket|network|net", t):
                isolation.append(f)
    isolation += [f for f in files if is_test(f) and re.search(r"(?i)no[-_]?network|isolated|offline", os.path.basename(f))]
    skip_risks = []
    for c, v in cmds.items():
        if re.search(r"\|\|\s*true|--passWithNoTests|exit 0", v):
            skip_risks.append(c)
    return {
        "boundary_tool_configs": sorted(set(cfg)),
        "architecture_check_commands": cmds,
        "architecture_check_scripts": arch_scripts,
        "architecture_check_runs_in_ci": in_ci,
        "architecture_check_runs_in_local_or_agent_gate": in_local_gate,
        "architecture_check_runs_in_pr_ci_traced": bool(pr_hits),
        "traced_checks": {
            "in_pr_ci": pr_hits,
            "schedule_only": traced.get("architecture_checks_schedule_only") or [],
            "other_ci_triggers": traced.get("architecture_checks_other_ci_triggers") or [],
            "in_git_hooks": traced.get("architecture_checks_in_git_hooks") or [],
            "in_agent_hooks": traced.get("architecture_checks_in_agent_hooks") or [],
        },
        "tracing_note": traced.get("note"),
        "contract_test_files": sorted(set(contract_files))[:20],
        "contract_tests_comparing_real_and_fake": sorted(set(contract_mentions))[:20],
        "test_network_or_process_isolation_signals": sorted(set(isolation))[:20],
        "commands_that_can_pass_when_failing": skip_risks,
        "not_measured": [
            "Whether public port types expose only permitted capabilities (needs design review).",
            "Whether check settings and config files are protected from agent edits (e.g. CODEOWNERS helps but enforcement is not measured).",
            "Whether missing config or a skipped required check fails rather than passes (only obvious '|| true' patterns are detected).",
        ],
    }


def guard_proof_signals(repo, files):
    proof = []
    planted = []
    for f in files:
        low = f.lower()
        if re.search(r"(?i)(arch|boundar|fitness|guard|lint|depcruise|dependency|import-?linter|contract).*(test|spec|check)|(test|spec).*(arch|boundar|fitness|guard)", os.path.basename(low)) \
                and (is_test(f) or "/tests/" in "/" + low or low.startswith("tests/")):
            proof.append(f)
        if re.search(r"(?i)violation|planted|forbidden|invalid|should[-_]fail|must[-_]fail|bad[-_]", low) and \
                re.search(r"(?i)arch|boundar|fitness|guard|depcruise|lint|fixture", low):
            planted.append(f)
    return {
        "tests_of_checks": sorted(set(proof))[:30],
        "planted_violation_fixtures": sorted(set(planted))[:30],
        "note": "File-name signals only. Whether each planted violation really fails its check is not measured (the audit does not run tests).",
    }


def context_size_signals(files, sizes, src_files):
    dirs = set()
    depths = []
    for f in files:
        parts = f.split("/")[:-1]
        depths.append(len(parts))
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    top_level = sorted({f.split("/")[0] for f in files if "/" in f})
    product = sorted(sizes[f] for f in src_files if not NON_PRODUCT_RE.search(f))
    n = len(product)
    def pct(p):
        return product[min(n - 1, int(p * (n - 1)))] if n else None
    over300 = [f for f in src_files if not NON_PRODUCT_RE.search(f) and sizes[f] > 300]
    over500 = [f for f in src_files if not NON_PRODUCT_RE.search(f) and sizes[f] > 500]
    return {
        "folders_total": len(dirs),
        "top_level_folders": top_level,
        "max_folder_depth": max(depths) if depths else 0,
        "median_folder_depth": statistics.median(depths) if depths else 0,
        "product_source_files": n,
        "lines_per_file": {"median": statistics.median(product) if n else None, "p75": pct(0.75), "p90": pct(0.9), "max": product[-1] if n else None},
        "file_size_budgets": {"soft_budget_lines": 300, "hard_budget_lines": 500},
        "files_over_300_lines": len(over300),
        "files_over_500_lines": len(over500),
        "share_files_over_300_lines": round(len(over300) / n, 3) if n else None,
        "share_files_over_500_lines": round(len(over500) / n, 3) if n else None,
        "largest_product_files": [{"path": f, "lines": sizes[f]} for f in sorted(
            (f for f in src_files if not NON_PRODUCT_RE.search(f)), key=lambda f: (-sizes[f], f))[:10]],
        "note": "Size limits are about keeping an agent's context small ('have your lens and reduce the context'). They are not a measure of boundary correctness.",
    }




def score_method(d, base):
    """Rebuild the rubric around the harness method. Guidance and enforcement are scored separately."""
    M = d["method"]
    H = M["agent_harness"]; E = M["environment"]; B = M["boundary_policy"]
    EN = M["enforcement"]; GP = M["guard_proof"]; CS = M["context_size"]
    old = {a["key"]: a for a in base["areas"]}
    areas = []

    def area(key, name, kind, checks, gaps, not_measured=None):
        pts = sum(p for p, ok, _ in checks if ok)
        a = {"key": key, "name": name, "kind": kind, "score": min(3, pts), "max": 3,
             "checks": [{"points": p, "met": bool(ok), "evidence": ev} for p, ok, ev in checks],
             "gaps": [g for ok, g in gaps if not ok]}
        if not_measured:
            a["not_measured"] = not_measured
        areas.append(a)

    # 1. Agent harness and worker briefs (GUIDANCE)
    has_instr = bool(H["instruction_files"])
    roles = set(H["roles_by_file_name"]) | set(H["roles_named_in_instructions_or_briefs"])
    has_roles = bool(H["subagent_definitions"] or H["role_or_brief_files"])
    ai_old = old["agent_instructions"]
    cmds_named = any(c["met"] for c in ai_old["checks"] if c["evidence"].startswith("commands referenced"))
    area("agent_harness", "Agent harness and worker briefs (guidance)", "guidance", [
        (1, has_instr, "agent instruction files: %s" % (", ".join(H["instruction_files"]) or "none found")),
        (1, has_roles, "subagent/role/brief files: %s" % (", ".join((H["subagent_definitions"] + H["role_or_brief_files"])[:10]) or "none found")),
        (1, len(roles) >= 2, "agent roles identified: %s" % (", ".join(sorted(roles)) or "none")),
        (1, cmds_named, "instructions name check commands: %s" % cmds_named),
    ], [
        (has_instr, "The agent gets no repo-specific instructions, so it guesses the commands, conventions and limits."),
        (has_roles, "There are no per-role briefs or subagent definitions, so each agent role has no written job description."),
        (len(roles) >= 2, "Fewer than two distinct agent roles are defined, so responsibilities like planning, building and reviewing aren't separated in writing."),
        (cmds_named, "The instructions don't name the commands the agent should run to check its work."),
    ])
    if d["agent_constraints"]["agent_instructions"]["commands_missing_in_repo"]:
        areas[-1]["score"] = min(areas[-1]["score"], 2)
        areas[-1]["cap_note"] = "Capped at 2 because instructions name commands that don't exist in the repo: " + \
            ", ".join(c["command"] for c in d["agent_constraints"]["agent_instructions"]["commands_missing_in_repo"])
    areas[-1]["note"] = "Guidance only. Instructions guide decisions but do not enforce them, so this area never counts as a check."

    # 2. Boundary policy in ADRs (GUIDANCE / recorded intent)
    has_adr = B["adr_count"] > 0
    badr = bool(B["boundary_related_adrs"])
    topics = set(B["boundary_topics_covered"])
    detail = bool(topics & {"ports", "adapters", "dependency_injection", "dependency_direction", "consumer_owned", "capabilities"})
    area("boundary_policy", "Boundary policy recorded in ADRs", "guidance", [
        (1, has_adr, "ADR files: %d %s" % (B["adr_count"], (", ".join(B["adr_files"][:6])) if has_adr else "")),
        (1, badr, "ADRs touching boundaries: %s" % (", ".join(B["boundary_related_adrs"][:6]) or "none found")),
        (1, detail, "boundary topics in ADRs (ports, adapters, injection, direction, capabilities): %s" % (", ".join(sorted(topics)) or "none")),
    ], [
        (has_adr, "Architecture decisions aren't recorded, so the agent can undo them without knowing."),
        (badr, "No ADR records the boundary policy, so nothing written tells the agent which dependency directions are allowed."),
        (detail, "No ADR describes ports, adapters, dependency injection or permitted dependency directions."),
    ], ["Whether the recorded boundary policy is sound (needs human review)."])

    # 3. Deterministic architecture enforcement (ENFORCEMENT)
    traced_sources = sorted(set(c["source"] for grp in EN.get("traced_checks", {}).values() for r in grp for c in r["check_sources"]))
    tools = bool(EN["boundary_tool_configs"] or EN["architecture_check_commands"] or EN["architecture_check_scripts"] or traced_sources)
    contract = bool(EN["contract_test_files"] or EN["contract_tests_comparing_real_and_fake"])
    area("architecture_enforcement", "Deterministic architecture enforcement", "enforcement", [
        (1, tools, "boundary/architecture check configs, commands or scripts: %s" % (", ".join(
            EN["boundary_tool_configs"] + list(EN["architecture_check_commands"]) + EN["architecture_check_scripts"]) or "none found")),
        (1, tools and EN["architecture_check_runs_in_ci"], "architecture check runs in CI: %s" % EN["architecture_check_runs_in_ci"]),
        (1, tools and EN["architecture_check_runs_in_local_or_agent_gate"], "architecture check runs in a local or agent gate: %s" % EN["architecture_check_runs_in_local_or_agent_gate"]),
        (1, contract, "contract test signals: %s" % (", ".join((EN["contract_test_files"] + EN["contract_tests_comparing_real_and_fake"])[:6]) or "none found")),
    ], [
        (tools, "The agent can add imports across subsystem boundaries, or reach storage or production adapters indirectly, and nothing catches it."),
        (tools and EN["architecture_check_runs_in_ci"], "No architecture check runs in CI, so boundary breaks can merge if reviewers miss them."),
        (tools and EN["architecture_check_runs_in_local_or_agent_gate"], "No local or agent gate runs the architecture check, so the agent doesn't get fast boundary feedback."),
        (contract, "No contract tests were found, so a fake adapter can drift from the real one without anything catching it."),
    ], EN["not_measured"])

    # 4. Proof the guard works
    proof = bool(GP["tests_of_checks"])
    planted = bool(GP["planted_violation_fixtures"])
    area("guard_proof", "Proof the guard works (tests of the checks)", "enforcement", [
        (2, proof, "tests of the architecture checks: %s" % (", ".join(GP["tests_of_checks"][:6]) or "none found")),
        (1, planted, "planted-violation fixtures: %s" % (", ".join(GP["planted_violation_fixtures"][:6]) or "none found")),
    ], [
        (proof, "Nothing tests the checks themselves, so a guard that silently stopped working would go unnoticed."),
        (planted, "No planted violations were found, so there is no evidence the guard fails on a forbidden import, a re-export bypass or a fake that breaks its contract."),
    ], [GP["note"]])

    # 5-7 carried over
    for k, kind in (("tests", "enforcement"), ("static_checks", "enforcement"), ("gates", "enforcement")):
        a = dict(old[k]); a["kind"] = kind; areas.append(a)

    # 8. Environment
    container = bool(E["compose_files"] or E["dockerfiles"] or E["devcontainer"])
    runner = bool(E["makefile_or_task_runner"] or E["setup_scripts"])
    envx = bool(E["env_example"])
    seeds_or_docs = bool(E["seed_data"] or E["readme_has_setup_section"] or E["tool_version_files"])
    area("environment", "Runnable development environment", "environment", [
        (1, container, "compose/Dockerfile/devcontainer: %s" % (", ".join(E["compose_files"] + E["dockerfiles"] + E["devcontainer"]) or "none found")),
        (1, runner, "Makefile/task runner/setup scripts: %s" % (", ".join(E["makefile_or_task_runner"] + E["setup_scripts"][:5]) or "none found")),
        (1, envx, ".env.example: %s" % (", ".join(E["env_example"]) or "none found")),
        (1, seeds_or_docs, "seed data / setup docs / tool versions: %s" % (", ".join(E["seed_data"][:3] + E["tool_version_files"]) or ("README setup section" if E["readme_has_setup_section"] else "none found"))),
    ], [
        (container, "No container or devcontainer setup, so an agent (or a new engineer) may not be able to start the app the same way every time."),
        (runner, "No Makefile, task runner or setup script gives one command to set up or start the app."),
        (envx, "No .env.example, so required configuration is undocumented and hard to reproduce."),
        (seeds_or_docs, "No seed data, setup notes or pinned tool versions to make a local environment reproducible."),
    ], [E["note"]])

    # 9. Context size
    n = CS["product_source_files"]
    s300 = CS["share_files_over_300_lines"]
    s500 = CS["share_files_over_500_lines"]
    med = CS["lines_per_file"]["median"]
    depth = CS["max_folder_depth"]
    area("context_size", "Context reduction: file-size budgets and folder structure", "context", [
        (1, n > 0 and med is not None and med <= 150, "median lines per product source file: %s" % med),
        (1, s300 is not None and s300 <= 0.10, "share of files over 300 lines: %s (%d files)" % (s300, CS["files_over_300_lines"])),
        (1, s500 is not None and s500 <= 0.02, "share of files over 500 lines: %s (%d files)" % (s500, CS["files_over_500_lines"])),
        (1, depth <= 8, "max folder depth: %s, folders: %s" % (depth, CS["folders_total"])),
    ], [
        (n > 0 and med is not None and med <= 150, "Typical files are long, so the agent has to read more context for each change."),
        (s300 is not None and s300 <= 0.10, "Many files exceed the 300-line soft budget, which makes the agent's working context larger."),
        (s500 is not None and s500 <= 0.02, "Some files exceed the 500-line hard budget, so a single file can crowd the agent's context."),
        (depth <= 8, "Folders are nested very deeply, which makes the codebase harder for an agent to navigate."),
    ])
    areas[-1]["note"] = CS["note"] + " Budgets: 300 lines soft, 500 lines hard (defaults chosen for this audit)."

    for k in ("specs_decisions", "change_review"):
        a = dict(old[k]); a["kind"] = "guidance" if k == "specs_decisions" else "process"; areas.append(a)

    # headline questions
    role_signal = has_roles or len(roles) >= 2
    if has_instr and role_signal and (cmds_named or bool(d["agent_constraints"]["agent_instructions"]["mentions_tests_must_pass"])):
        q1 = "yes"
    elif has_instr or role_signal:
        q1 = "partial"
    else:
        q1 = "no"
    env_count = sum([container, runner, envx, seeds_or_docs])
    q2 = "yes" if env_count >= 3 else "partial" if env_count >= 1 else "no"
    ci = d["agent_constraints"]["ci_gates"]
    q3 = "partial" if ci["ci_files"] else "no"
    headline = [
        {"question": "Do you have an agent system or harness where each agent knows its job and can check its own work?",
         "answer": q1,
         "evidence": {"instruction_files": H["instruction_files"], "role_or_brief_files": H["role_or_brief_files"],
                      "subagent_definitions": H["subagent_definitions"], "roles": sorted(roles),
                      "instructions_name_check_commands": cmds_named}},
        {"question": "Can you spin up the application in an environment?",
         "answer": q2,
         "evidence": {k: E[k] for k in ("compose_files", "dockerfiles", "devcontainer", "makefile_or_task_runner", "setup_scripts", "seed_data", "env_example", "tool_version_files")}},
        {"question": "Do you have CI?",
         "answer": q3,
         "evidence": {"ci_files": ci["ci_files"], "runs_on_pull_request": ci["runs_on_pull_request"]},
         "merge_gating": "not measured",
         "note": "Whether CI is required to pass before merge is a repository setting that isn't stored in the code, so 'yes' is not given from repo files alone." if ci["ci_files"] else "No CI configuration found."},
    ]

    scored = [a for a in areas if a["score"] is not None]
    total = sum(a["score"] for a in scored)
    max_total = 3 * len(scored)
    pct = int(round(100.0 * total / max_total)) if max_total else None
    grade = None if pct is None else ("A" if pct >= 85 else "B" if pct >= 70 else "C" if pct >= 55 else "D" if pct >= 40 else "F")
    enf = [a for a in scored if a["kind"] == "enforcement"]
    enf_pct = int(round(100.0 * sum(a["score"] for a in enf) / (3 * len(enf)))) if enf else None
    gaps = []
    order = {"enforcement": 0, "environment": 1, "guidance": 2, "process": 3, "context": 4}
    for a in sorted(scored, key=lambda a: (order.get(a["kind"], 9), a["score"])):
        for g in a["gaps"]:
            gaps.append({"area": a["name"], "kind": a["kind"], "gap": g})
    return {
        "headline_questions": headline,
        "areas": areas,
        "total_points": total, "max_points": max_total,
        "overall_score_out_of_100": pct, "grade": grade,
        "enforcement_score_out_of_100": enf_pct,
        "areas_not_measured": [a["name"] for a in areas if a["score"] is None],
        "machine_verified_summary": "The overall score is the share of measured points in place. The enforcement score counts only deterministic checks (architecture enforcement, proof the guard works, tests, static checks, hooks and CI gates). Guidance areas (agent briefs, ADRs, specs) are reported separately and never count as enforcement.",
        "gaps_ranked": gaps,
        "scoring_rules": "Each area scores 0-3 from fixed checks (checks[].points), capped at 3. Overall = round(100 * points / max points), excluding areas marked not measured. Grades: A>=85, B>=70, C>=55, D>=40, F<40. Headline answers: yes / partial / no.",
    }


def collect(repo, max_commits):
    data = _collect_raw(repo, max_commits)
    data["scores"] = score_method(data, score_constraints(data, data["agent_constraints"]))
    return data




# ================================================================ v3.1 additions

# ---------------------------------------------------------------- generated files
LOCKFILE_RE = re.compile(
    r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|poetry\.lock|uv\.lock|Pipfile\.lock|"
    r"Gemfile\.lock|Cargo\.lock|go\.sum|composer\.lock|pubspec\.lock|packages\.lock\.json|flake\.lock)$")
MINIFIED_NAME_RE = re.compile(r"(?i)(\.min\.(js|css|mjs|cjs)$|[-.]bundle\.(js|mjs|cjs|css)$|\.bundle\.|\.chunk\.js$)")
BUILD_DIR_RE = re.compile(r"(^|/)(dist|out|\.next|coverage|vendor|node_modules|\.nuxt|\.output|\.svelte-kit)/", re.I)
AMBIGUOUS_BUILD_DIR_RE = re.compile(r"(^|/)(build|target)/", re.I)
BUILD_OUTPUT_EXT = {".js", ".mjs", ".cjs", ".css", ".map"}
SOURCE_EXT_IN_BUILD = {".ts", ".tsx", ".mts", ".cts", ".py", ".go", ".rs", ".java", ".kt", ".rb", ".sh", ".json", ".toml", ".yaml", ".yml"}
GEN_NAME_RE = re.compile(r"(?i)\.min\.(js|css)$|\.pb\.go$|_pb2\.py$|\.generated\.|\.g\.dart$|\.d\.ts$")
BUNDLE_HEADER_RE = re.compile(
    r"@generated|Code generated by|GENERATED FILE|DO NOT EDIT|webpackBootstrap|__webpack_require__|"
    r"\(c\) Facebook|sourceMappingURL=.*\.map|Generated by (esbuild|rollup|vite|bun)", re.I)
LONG_LINE_CHARS = 1000


def _ga_pattern_to_regex(pattern):
    """Translate a .gitattributes glob to a regex (subset: *, **, ?, leading /)."""
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    p = pattern.lstrip("/")
    dir_only = p.endswith("/")
    if dir_only:
        p = p[:-1]
    out = ""
    i = 0
    while i < len(p):
        c = p[i]
        if p.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
            continue
        if p.startswith("**", i):
            out += ".*"
            i += 2
            continue
        if c == "*":
            out += "[^/]*"
        elif c == "?":
            out += "[^/]"
        else:
            out += re.escape(c)
        i += 1
    prefix = "^" if anchored else "^(?:.*/)?"
    suffix = "(?:/.*)?$" if not pattern.endswith("/") or True else "$"
    return re.compile(prefix + out + suffix), dir_only


def parse_gitattributes(repo, files):
    """Return list of (regex, base_dir, generated: bool, source_attr) from all .gitattributes files."""
    rules = []
    for ga in sorted(f for f in files if os.path.basename(f) == ".gitattributes"):
        base = os.path.dirname(ga)
        for ln in (read_text(repo, ga) or "").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            parts = ln.split()
            if len(parts) < 2:
                continue
            pattern, attrs = parts[0], parts[1:]
            gen = None
            why = None
            for a in attrs:
                if a in ("linguist-generated", "linguist-generated=true") or a == "linguist-vendored":
                    gen, why = True, a
                elif a in ("-linguist-generated", "linguist-generated=false"):
                    gen, why = False, a
                elif a == "-diff" and gen is None:
                    gen, why = True, "-diff"
            if gen is None:
                continue
            try:
                rx, _ = _ga_pattern_to_regex(pattern)
            except re.error:
                continue
            rules.append((rx, base, gen, "%s: %s %s" % (ga, pattern, why)))
    return rules


def gitattributes_generated(path, rules):
    result = None
    why = None
    for rx, base, gen, src in rules:
        rel = path
        if base:
            if not path.startswith(base + "/"):
                continue
            rel = path[len(base) + 1:]
        if rx.match(rel):
            result, why = gen, src  # later rules override earlier ones, as git does
    return (result is True), why


def generated_reason(repo, path, rules):
    ga, why = gitattributes_generated(path, rules)
    if why and not ga and why.endswith(("false", "-linguist-generated")):
        return None  # explicitly marked as not generated
    if ga:
        return "gitattributes (" + why + ")"
    if LOCKFILE_RE.search(path):
        return "lockfile"
    if BUILD_DIR_RE.search(path):
        return "build/vendor directory"
    if AMBIGUOUS_BUILD_DIR_RE.search(path) and ext(path) in BUILD_OUTPUT_EXT:
        return "build output directory (compiled file)"
    if MINIFIED_NAME_RE.search(path) or GEN_NAME_RE.search(path):
        return "minified/generated file name"
    if ext(path) in CODE_EXT | {".css", ".json", ".map"}:
        full = os.path.join(repo, path)
        try:
            if os.path.islink(full) or not os.path.isfile(full):
                return None
            size = os.path.getsize(full)
            if size == 0 or size > 20_000_000:
                return None
            with open(full, "rb") as fh:
                data = fh.read(2_000_000)
            if b"\0" in data[:8000]:
                return None
            text = data.decode("utf-8", errors="replace")
        except Exception:
            return None
        lines = text.splitlines()
        head = "\n".join(lines[:5])
        if BUNDLE_HEADER_RE.search(head):
            return "generated/bundle header"
        if lines:
            longest = max(len(l) for l in lines)
            if longest > LONG_LINE_CHARS and (len(lines) <= 50 or longest / max(1, len(text)) > 0.05):
                return "very long lines (likely minified or bundled)"
    return None


def detect_generated(repo, files, history_paths):
    rules = parse_gitattributes(repo, files)
    reasons = {}
    for f in files:
        r = generated_reason(repo, f, rules)
        if r:
            reasons[f] = r
    # paths seen in history but deleted since: apply gitattributes, names, dirs, lockfiles
    for p in sorted(history_paths):
        if p in reasons or p in set(files):
            continue
        ga, why = gitattributes_generated(p, rules)
        if ga:
            reasons[p] = "gitattributes (" + why + ")"
        elif LOCKFILE_RE.search(p):
            reasons[p] = "lockfile"
        elif BUILD_DIR_RE.search(p):
            reasons[p] = "build/vendor directory"
        elif AMBIGUOUS_BUILD_DIR_RE.search(p) and ext(p) in BUILD_OUTPUT_EXT:
            reasons[p] = "build output directory (compiled file)"
        elif MINIFIED_NAME_RE.search(p) or GEN_NAME_RE.search(p):
            reasons[p] = "minified/generated file name"
    by_reason = Counter(reasons.values())
    return reasons, {
        "gitattributes_rules": [r[3] for r in rules],
        "excluded_count": len(reasons),
        "excluded_by_reason": dict(sorted(by_reason.items())),
        "excluded_files_sample": [{"path": p, "reason": reasons[p]} for p in sorted(reasons)[:40]],
        "excluded_top_level_dirs": sorted({"%s/" % p.split("/")[0] if "/" in p else p for p in reasons}),
        "rules": "Excluded: .gitattributes linguist-generated / linguist-vendored / -diff, lockfiles, build and vendor directories (dist, out, .next, coverage, vendor, node_modules; build/ and target/ only for compiled .js/.css/.map output, since some repos keep hand-written build scripts there), minified or bundled file names, generated/bundle headers, and files with very long lines (over %d characters)." % LONG_LINE_CHARS,
    }


def source_only_commit_stats(commits, generated):
    if not commits:
        return {"commits_analyzed": 0}
    sizes, raw_sizes = [], []
    files_per = []
    gen_lines = 0
    for c in commits:
        src = 0
        raw = 0
        nf = 0
        for path, a, d in c.get("file_stats", []):
            raw += a + d
            if path in generated:
                gen_lines += a + d
                continue
            src += a + d
            nf += 1
        sizes.append(src)
        raw_sizes.append(raw)
        files_per.append(nf)
    n = len(commits)
    return {
        "commits_analyzed": n,
        "median_lines_changed_per_commit": statistics.median(sizes),
        "p90_lines_changed_per_commit": sorted(sizes)[int(0.9 * (n - 1))],
        "share_commits_over_500_lines": round(sum(1 for s in sizes if s > 500) / n, 3),
        "share_commits_over_1000_lines": round(sum(1 for s in sizes if s > 1000) / n, 3),
        "median_files_per_commit": statistics.median(files_per),
        "generated_lines_changed_in_window": gen_lines,
        "raw_median_lines_changed_per_commit": statistics.median(raw_sizes),
    }


# ---------------------------------------------------------------- tracing CI and hooks
GATE_CMD_RE = re.compile(
    r"(?i)(\btests?\b|\btest[:\-_]|pytest|vitest|jest|mocha|lint|eslint|biome|oxlint|ruff|typecheck|type-check|"
    r"\btsc\b|mypy|pyright|\bbuild\b|\barch\b|arch:|depcruise|dependency-cruiser|knip|\bcheck\b|check[:\-_]|verify|boundaries|ports)")
REPORT_RE = re.compile(
    r"(?i)(comment|issue|report|summary|notify|notification|slack|upload|artifact|annotat|badge|label|publish|"
    r"post[- ]|deploy|release|status[- ]update|coverage[- ]report)")


GH_TRIGGERS = {"push", "pull_request", "pull_request_target", "schedule", "workflow_dispatch", "workflow_call",
               "workflow_run", "merge_group", "release", "issues", "issue_comment", "pull_request_review",
               "pull_request_review_comment", "check_suite", "create", "delete", "deployment", "fork", "watch",
               "repository_dispatch", "status", "milestone", "label"}


def workflow_triggers(text):
    lines = text.splitlines()
    trig = set()
    for i, ln in enumerate(lines):
        m = re.match(r"^(['\"]?)on\1\s*:\s*(.*)$", ln)
        if not m:
            continue
        rest = m.group(2).split("#")[0].strip()
        if rest:
            trig.update(t for t in re.findall(r"[a-z_]+", rest) if t in GH_TRIGGERS)
            break
        child_indent = None
        for l2 in lines[i + 1:]:
            if not l2.strip() or l2.strip().startswith("#"):
                continue
            ind = len(l2) - len(l2.lstrip())
            if ind == 0:
                break
            if child_indent is None:
                child_indent = ind
            if ind != child_indent:
                continue
            mm = re.match(r"^\s*(?:-\s*)?['\"]?([a-z_]+)['\"]?\s*:?\s*$", l2) or re.match(r"^\s*([a-z_]+)\s*:", l2)
            if mm and mm.group(1) in GH_TRIGGERS:
                trig.add(mm.group(1))
        break
    return sorted(trig)


def workflow_steps(path, text):
    """Parse GitHub workflow run steps with their job, name, run text and allow-failure flags."""
    lines = text.splitlines()
    n = len(lines)

    def indent_of(l):
        return len(l) - len(l.lstrip())

    # locate jobs:
    jobs_start = None
    for i, ln in enumerate(lines):
        if re.match(r"^jobs\s*:", ln):
            jobs_start = i
            break
    if jobs_start is None:
        return []
    steps = []
    job = None
    job_indent = None
    i = jobs_start + 1
    while i < n:
        ln = lines[i]
        st = ln.strip()
        ind = indent_of(ln)
        if st and ind == 0 and not st.startswith("#"):
            break
        if not st or st.startswith("#"):
            i += 1
            continue
        mj = re.match(r"^\s*([A-Za-z0-9_\-]+)\s*:\s*$", ln)
        if mj and (job_indent is None or ind == job_indent):
            job_indent = ind
            job = mj.group(1)
            i += 1
            continue
        if re.match(r"^\s*steps\s*:", ln):
            steps_indent = ind
            i += 1
            cur = None
            item_indent = None
            while i < n:
                l2 = lines[i]
                s2 = l2.strip()
                i2 = indent_of(l2)
                if s2 and not s2.startswith("#") and i2 <= steps_indent:
                    break
                is_item = bool(re.match(r"^\s*-\s+", l2)) and (item_indent is None or i2 == item_indent)
                if is_item:
                    item_indent = i2
                    if cur:
                        steps.append(cur)
                    cur = {"file": path, "line": i + 1, "job": job, "name": "", "run": "",
                           "continue_on_error": False, "allow_failure": False, "flag_line": None,
                           "_lines": [], "_item_indent": i2}
                if cur is not None:
                    cur["_lines"].append((i + 1, l2))
                i += 1
            if cur:
                steps.append(cur)
            continue
        i += 1

    out = []
    for s in steps:
        body = s.pop("_lines")
        base = s.pop("_item_indent")
        k = 0
        while k < len(body):
            lineno, l = body[k]
            content = re.sub(r"^\s*(-\s+)?", "", l)
            mk = re.match(r"^(name|run|continue-on-error|allow_failure)\s*:\s*(.*)$", content)
            if mk:
                key, val = mk.group(1), mk.group(2).strip()
                if key == "name" and not s["name"]:
                    s["name"] = val.strip("'\"")
                elif key == "continue-on-error" and val.lower().startswith("true"):
                    s["continue_on_error"] = True
                    s["flag_line"] = lineno
                elif key == "allow_failure" and val.lower().startswith("true"):
                    s["allow_failure"] = True
                    s["flag_line"] = lineno
                elif key == "run":
                    if val in ("|", ">", "|-", ">-", "|+", ">+"):
                        block = []
                        k2 = k + 1
                        while k2 < len(body):
                            ln2 = body[k2][1]
                            if ln2.strip() and indent_of(ln2) <= base + 1:
                                break
                            block.append(ln2.strip())
                            k2 += 1
                        s["run"] = "\n".join(block).strip()
                        k = k2
                        continue
                    s["run"] = val
            k += 1
        if s["run"] or s["continue_on_error"] or s["allow_failure"]:
            out.append(s)
    return out


LOCAL_FILE_RE = re.compile(r"(?:^|[\s'\"=(])((?:\./)?(?:[\w.\-]+/)*[\w.\-]+\.(?:mjs|cjs|js|ts|mts|cts|py|sh|bash|rb))(?=$|[\s'\"),;])")
PM_RUN_RE = re.compile(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+|run-script\s+)?([A-Za-z0-9:_\-.]+)")
PM_SKIP = {"install", "ci", "i", "add", "exec", "dlx", "x", "npx", "create", "init", "publish", "audit", "outdated",
           "why", "ls", "list", "info", "config", "cache", "link", "remove", "update", "upgrade", "dedupe", "store",
           "pkg", "version", "set", "get", "workspace", "workspaces", "filter", "-r", "recursive"}

ARCH_NAME_RE = re.compile(
    r"(?i)(arch(?!ive)|boundar|\bports?\b|ports[-_.]|[-_.]ports|layers?[-_.]|[-_.]layers?\b|depcruise|dependency-cruiser|"
    r"import-?linter|fitness|import[-_]rules)")
ARCH_CONTENT_RE = re.compile(
    r"(?i)(no-restricted-imports|import/no-cycle|boundaries/|eslint-plugin-boundaries|dependency-cruiser|depcruise|"
    r"import-linter|archunit|\bports/[\w-]+|boundary|boundaries|architecture (check|rule)|layer(ing)? (rule|violation)|"
    r"dependency direction|forbidden import)")


def load_package_scripts(repo, files):
    scripts = {}
    for f in files:
        if os.path.basename(f) == "package.json":
            try:
                pj = json.loads(read_text(repo, f) or "{}")
            except Exception:
                continue
            d = os.path.dirname(f)
            for k, v in (pj.get("scripts") or {}).items():
                if isinstance(v, str):
                    scripts[(d, k)] = v
    return scripts


def makefile_recipes(repo, fset):
    out = {}
    for mf in ("Makefile", "makefile", "GNUmakefile", "justfile", "Justfile"):
        if mf in fset:
            t = read_text(repo, mf) or ""
            for m in re.finditer(r"(?m)^([A-Za-z0-9_./\-]+)\s*:[^=\n]*(?:\n((?:[ \t]+[^\n]*\n?)*))", t):
                out[m.group(1)] = m.group(2) or ""
    return out


def trace_command(repo, fset, cmd, scripts, recipes, pkg_dir="", depth=0, seen=None, chain=None):
    """Follow a shell command into npm scripts, make targets and repo-local files.
    Returns (arch_hits, visited) where arch_hits lists (file_or_command, reason)."""
    if seen is None:
        seen = set()
    if chain is None:
        chain = []
    hits = []
    if depth > 5:
        return hits, chain
    for segment in re.split(r"&&|\|\||;|\n|\|", cmd):
        seg = segment.strip()
        if not seg:
            continue
        # package manager scripts
        for m in PM_RUN_RE.finditer(seg):
            name = m.group(1)
            if name in PM_SKIP or name.startswith("-"):
                continue
            key = None
            if (pkg_dir, name) in scripts:
                key = (pkg_dir, name)
            elif ("", name) in scripts:
                key = ("", name)
            if key and ("script", key) not in seen:
                seen.add(("script", key))
                label = "package.json scripts.%s" % name if not key[0] else "%s/package.json scripts.%s" % (key[0], name)
                chain.append(label + ": " + scripts[key][:120])
                if ARCH_NAME_RE.search(name):
                    hits.append((label, "script name suggests an architecture/boundary check"))
                h, _ = trace_command(repo, fset, scripts[key], scripts, recipes, key[0], depth + 1, seen, chain)
                hits += h
        # make targets
        for m in re.finditer(r"\bmake\s+([A-Za-z0-9_./\-]+)", seg):
            tgt = m.group(1)
            if tgt in recipes and ("make", tgt) not in seen:
                seen.add(("make", tgt))
                chain.append("make " + tgt)
                h, _ = trace_command(repo, fset, recipes[tgt], scripts, recipes, pkg_dir, depth + 1, seen, chain)
                hits += h
        # local files
        for m in LOCAL_FILE_RE.finditer(seg):
            p = m.group(1)
            p = p[2:] if p.startswith("./") else p
            cands = [p] + ([pkg_dir + "/" + p] if pkg_dir else [])
            target = next((c for c in cands if c in fset), None)
            if target is None or ("file", target) in seen:
                continue
            seen.add(("file", target))
            chain.append(target)
            text = read_text(repo, target) or ""
            reasons = []
            if ARCH_NAME_RE.search(os.path.basename(target)):
                reasons.append("file name suggests an architecture/boundary check")
            cm = sorted(set(x.group(0).lower() for x in ARCH_CONTENT_RE.finditer(text)))
            if cm:
                reasons.append("content mentions: " + ", ".join(cm[:5]))
            # custom eslint plugin with its own rules
            if re.search(r"rules\s*:\s*\{", text) and re.search(r"(?i)(create\s*\(|context\.report|createRule)", text) \
                    and re.search(r"(?i)import|require|process|network|spawn|fetch|boundar|port|layer|adapter", text):
                reasons.append("defines custom lint rules about imports, boundaries or external access")
            if reasons:
                hits.append((target, "; ".join(reasons)))
            # follow files/scripts referenced inside it (e.g. a shell wrapper)
            if target.endswith((".sh", ".bash")) or depth < 3:
                inner = "\n".join(l for l in text.splitlines() if LOCAL_FILE_RE.search(l) or PM_RUN_RE.search(l))
                if inner:
                    h, _ = trace_command(repo, fset, inner, scripts, recipes, os.path.dirname(target) if target.endswith((".sh", ".bash")) else "", depth + 1, seen, chain)
                    hits += h
        # command text itself names a known tool
        if re.search(ENFORCE_TOOLS, seg) or re.search(r"(?i)\barch:(check|lint)\b|\bcheck:(arch|boundaries)\b", seg):
            hits.append((seg[:100], "command names an architecture/boundary tool"))
    # dedupe
    uniq = []
    for h in hits:
        if h not in uniq:
            uniq.append(h)
    return uniq, chain


def trace_architecture_checks(repo, files, fset, ci_files):
    scripts = load_package_scripts(repo, files)
    recipes = makefile_recipes(repo, fset)
    results = []
    workflows = {}
    for wf in ci_files:
        if not wf.startswith(".github/workflows/"):
            text = read_text(repo, wf) or ""
            # non-GitHub CI: scan whole file as one step
            hits, chain = trace_command(repo, fset, text, scripts, recipes)
            trig = ["pull_request"] if re.search(r"(?i)pull_request|merge_request", text) or wf in (".gitlab-ci.yml", "Jenkinsfile") else []
            workflows[wf] = trig
            if hits:
                results.append({"ci_file": wf, "job": None, "step": None, "line": None, "triggers": trig,
                                "gates_pull_requests": bool(trig), "schedule_only": False,
                                "check_sources": [{"source": h[0], "reason": h[1]} for h in hits], "resolved": chain[:10]})
            continue
        text = read_text(repo, wf) or ""
        trig = workflow_triggers(text)
        workflows[wf] = trig
        gates_pr = "pull_request" in trig or "pull_request_target" in trig or "merge_group" in trig
        schedule_only = "schedule" in trig and not gates_pr and "push" not in trig
        for st in workflow_steps(wf, text):
            if not st["run"]:
                continue
            hits, chain = trace_command(repo, fset, st["run"], scripts, recipes)
            if hits:
                results.append({"ci_file": wf, "job": st["job"], "step": st["name"] or None, "line": st["line"],
                                "triggers": trig, "gates_pull_requests": gates_pr, "schedule_only": schedule_only,
                                "check_sources": [{"source": h[0], "reason": h[1]} for h in hits],
                                "resolved": chain[:10]})
    # hooks
    hook_results = []
    hook_files = sorted(f for f in files if re.match(r"^(\.husky/(?!_/).+|\.githooks/.+|\.git-hooks/.+)$", f) and not f.endswith(".md"))
    pc = ".pre-commit-config.yaml" if ".pre-commit-config.yaml" in fset else (".pre-commit-config.yml" if ".pre-commit-config.yml" in fset else None)
    if pc:
        hook_files.append(pc)
    for hf in hook_files:
        text = read_text(repo, hf) or ""
        hits, chain = trace_command(repo, fset, text, scripts, recipes)
        if hits:
            hook_results.append({"hook_file": hf, "check_sources": [{"source": h[0], "reason": h[1]} for h in hits],
                                 "resolved": chain[:10]})
    agent_hook_files = agent_hook_files_list(files)
    agent_results = []
    for af in agent_hook_files:
        text = read_text(repo, af) or ""
        cmds = "\n".join(re.findall(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)"', text))
        hits, chain = trace_command(repo, fset, cmds or text, scripts, recipes)
        if hits:
            agent_results.append({"hook_file": af, "check_sources": [{"source": h[0], "reason": h[1]} for h in hits]})
    pr = [r for r in results if r["gates_pull_requests"]]
    sched = [r for r in results if r["schedule_only"]]
    other = [r for r in results if not r["gates_pull_requests"] and not r["schedule_only"]]
    return {
        "architecture_checks_in_pr_ci": pr,
        "architecture_checks_schedule_only": sched,
        "architecture_checks_other_ci_triggers": other,
        "architecture_checks_in_git_hooks": hook_results,
        "architecture_checks_in_agent_hooks": agent_results,
        "workflow_triggers": workflows,
        "note": "Traced from CI run: steps and hook files through package.json scripts, make targets and repo-local files. A check that runs only on a schedule is reported separately and does not count as a pull-request gate.",
    }


def agent_hook_files_list(files):
    out = []
    for f in files:
        if f in (".claude/settings.json", ".claude/settings.local.json", ".cursor/hooks.json", "hooks/hooks.json", ".codex/hooks.json"):
            out.append(f)
        elif re.search(r"(^|/)hooks/[^/]+\.json$", f) and re.search(r"(^|/)(plugins?|\.claude|\.cursor)/", f):
            out.append(f)
    return sorted(set(out))


def agent_hooks_detail(repo, files, fset):
    found = []
    for f in agent_hook_files_list(files):
        t = read_text(repo, f) or ""
        events = []
        try:
            j = json.loads(t)
            h = j.get("hooks", j) if isinstance(j, dict) else {}
            if isinstance(h, dict):
                events = sorted(k for k in h.keys() if isinstance(k, str))
        except Exception:
            events = sorted(set(re.findall(r'"(PreToolUse|PostToolUse|Stop|SubagentStop|SessionStart|UserPromptSubmit|Notification|PreCompact|beforeShellExecution|afterFileEdit)"', t)))
        has_hooks = '"hooks"' in t or bool(events)
        if has_hooks:
            cmds = re.findall(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)"', t)
            found.append({"file": f, "events": events[:15], "commands_count": len(cmds)})
    return {
        "agent_hooks_found": found,
        "locations_checked": [".claude/settings.json", ".claude/settings.local.json", ".cursor/hooks.json",
                              "hooks/hooks.json", "plugins/*/hooks/*.json", "**/hooks/hooks.json"],
        "note": "Only hooks committed in the repository can be seen. User-level hooks (for example ~/.claude/settings.json) and hooks installed outside the repo are not measured.",
    }


def classify_allow_failure(repo, ci_files):
    gate, info = [], []
    for wf in ci_files:
        text = read_text(repo, wf) or ""
        if not wf.startswith(".github/workflows/"):
            for i, ln in enumerate(text.splitlines(), 1):
                if re.search(r"allow_failure\s*:\s*true|continue-on-error\s*:\s*true", ln):
                    info.append({"location": "%s:%d" % (wf, i), "step": None, "reason": "non-GitHub CI; step type not classified"})
            continue
        for st in workflow_steps(wf, text):
            if not (st["continue_on_error"] or st["allow_failure"]):
                continue
            desc = (st["name"] or "") + "\n" + st["run"]
            loc = "%s:%d" % (wf, st.get("flag_line", st["line"]))
            entry = {"location": loc, "job": st["job"], "step": st["name"] or None,
                     "flag": "continue-on-error" if st["continue_on_error"] else "allow_failure"}
            run_wo_read = "\n".join(l for l in st["run"].splitlines() if not re.match(r"^\s*read\b", l))
            if REPORT_RE.search(desc) and not GATE_CMD_RE.search(run_wo_read):
                entry["reason"] = "reporting step (issues, comments, reports)"
                info.append(entry)
            elif GATE_CMD_RE.search(run_wo_read):
                entry["reason"] = "gate-like command allowed to fail"
                gate.append(entry)
            elif REPORT_RE.search(desc):
                entry["reason"] = "reporting step (issues, comments, reports)"
                info.append(entry)
            else:
                entry["reason"] = "not recognised as a gate command"
                info.append(entry)
    # '|| true' / --passWithNoTests inside run steps
    for wf in ci_files:
        if not wf.startswith(".github/workflows/"):
            continue
        text = read_text(repo, wf) or ""
        for st in workflow_steps(wf, text):
            for off, ln in enumerate(st["run"].splitlines()):
                if not re.search(r"\|\|\s*(true|:)|--passWithNoTests", ln):
                    continue
                entry = {"location": "%s (step at line %d)" % (wf, st["line"]), "job": st["job"],
                         "step": st["name"] or None, "flag": "|| true / --passWithNoTests"}
                if re.match(r"^\s*read\b", ln) or REPORT_RE.search((st["name"] or "") + " " + ln) and not GATE_CMD_RE.search(ln):
                    entry["reason"] = "not a gate (shell read or reporting command)"
                    info.append(entry)
                elif GATE_CMD_RE.search(ln):
                    entry["reason"] = "gate-like command allowed to fail"
                    gate.append(entry)
                else:
                    entry["reason"] = "not recognised as a gate command"
                    info.append(entry)
    key = lambda e: (e["location"], e.get("step") or "")
    return sorted(gate, key=key), sorted(info, key=key)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--out", help="write JSON to this file instead of stdout (use a path outside the repo, e.g. /tmp)")
    ap.add_argument("--max-commits", type=int, default=500)
    a = ap.parse_args()
    try:
        data = collect(a.repo, a.max_commits)
    except Exception as e:  # never crash the audit; report the failure
        data = {"helper_version": VERSION, "error": "%s: %s" % (type(e).__name__, e)}
    text = json.dumps(data, indent=2)
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
        print("wrote " + a.out)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
