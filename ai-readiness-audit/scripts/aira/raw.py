"""ai-readiness-audit helper: raw."""

import json
import os
import re
from collections import Counter
from datetime import datetime, timezone

from .agent_hooks import agent_hooks_detail
from .ciparse import parse_ci_gates
from .citests import ci_files_running_tests
from .citrace import trace_architecture_checks
from .common import CODE_EXT, GENERATED_RE, VERSION, ext, is_skipped, is_test, line_count, list_files, product_filter, read_text, repo_identity, run_git
from .generated import detect_generated
from .gitstats import churn_and_coupling, delivery_stats, git_info, recent_fix_commits, source_only_commit_stats
from .hygiene import hygiene_signals
from .inlinetests import inline_test_lines
from .knip_run import run_knip
from .method_signals import boundary_policy_signals, context_size_signals, enforcement_signals, guard_proof_signals
from .repo_docs import ai_setup_signals, code_health_signals, docs_signals
from .secrets import scan_secrets
from .signals import agent_instruction_analysis, detect_languages, environment_signals, harness_signals, type_strictness


def _collect_raw(repo, max_commits, knip=False):  # noqa: C901 - legacy collector; see docs/adr/0002
    repo = os.path.abspath(repo)
    files, listing = list_files(repo)
    files = [f for f in files if not is_skipped(f)]
    fset = set(files)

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
    inline_tests = {f: n for f, n in ((f, inline_test_lines(f, texts[f])) for f in src_files) if n}
    inline_loc = sum(inline_tests.values())
    src_loc = sum(sizes[f] for f in src_files) - inline_loc
    test_loc = sum(sizes[f] for f in test_files if f in sizes) + inline_loc
    test_files += sorted(inline_tests)

    ci_files = [
        f
        for f in files
        if re.match(
            r"^(\.github/workflows/.+\.ya?ml|\.gitlab-ci\.yml|\.circleci/config\.yml|azure-pipelines\.yml|"
            r"Jenkinsfile|bitbucket-pipelines\.yml|\.travis\.yml|\.buildkite/.+|cloudbuild\.ya?ml|appveyor\.yml)$",
            f,
        )
    ]
    ci_runs_tests = ci_files_running_tests(repo, files, fset, ci_files)

    test_cmds = {}
    pkg = read_text(repo, "package.json") if "package.json" in fset else None
    pkg_json = None
    if pkg:
        try:
            pkg_json = json.loads(pkg)
            test_cmds["package.json:scripts.test"] = (pkg_json.get("scripts") or {}).get("test")
        except Exception:
            pkg_json = None
    for mf, pat in [
        ("Makefile", r"(?m)^test\s*:"),
        ("pyproject.toml", r"\[tool\.pytest"),
        ("pytest.ini", r"."),
        ("Cargo.toml", r"."),
        ("go.mod", r"."),
        ("Gemfile", r"(?i)rspec|minitest"),
        ("composer.json", r"(?i)phpunit|pest"),
    ]:
        if mf in fset:
            t = read_text(repo, mf) or ""
            if re.search(pat, t):
                test_cmds[mf] = "test configuration present"

    # hotspots
    non_product = product_filter(src_files, sizes)
    churn = churn_and_coupling(commits)
    churn = Counter({f: n for f, n in churn.items() if f not in generated_set})
    code_churn = {f: n for f, n in churn.items() if f in sizes and not is_test(f) and not non_product.search(f)}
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
        if non_product.search(f):
            continue
        ch = code_churn.get(f, 0)
        fx = fix_touch.get(f, 0)
        score = 0.5 * ch / max_churn + 0.3 * sizes[f] / max_size + 0.2 * (fx / max(1, ch)) if ch else 0.3 * sizes[f] / max_size
        scored.append((round(score, 3), f, ch, sizes[f], fx))
    scored.sort(reverse=True)
    hotspots = [
        {
            "path": f,
            "risk_score": s,
            "changes_in_window": ch,
            "lines": ln,
            "fix_commits_touching": fx,
        }
        for s, f, ch, ln, fx in scored[:15]
    ]

    _docs = docs_signals(repo, files)
    readme_info, docs_dirs, adr, arch_docs, pr_templates, issue_templates, contributing, changelog, md_files = (
        _docs[k] for k in ["readme_info", "docs_dirs", "adr", "arch_docs", "pr_templates", "issue_templates", "contributing", "changelog", "md_files"]
    )
    ai_setup = ai_setup_signals(repo, files)["ai_setup"]
    _ch = code_health_signals(repo, files, fset, pkg_json)
    lint_cfg, fmt_cfg, scripts, typed, type_signals, lockfiles, dependabot, lock_age, dep_counts = (
        _ch[k] for k in ["lint_cfg", "fmt_cfg", "scripts", "typed", "type_signals", "lockfiles", "dependabot", "lock_age", "dep_counts"]
    )
    secrets = scan_secrets(repo, files)

    # ---- evolvability / fitness functions: automated checks that guard structure and quality
    ff = {}
    boundary_files = [
        f
        for f in files
        if re.search(
            r"(^|/)(\.dependency-cruiser\.[cm]?js|dependency-cruiser\.config\.[cm]?js|\.dependency-cruiser\.json|"
            r"\.importlinter|importlinter(\.ini|\.cfg)?|\.madgerc|archunit.*|deptrac\.ya?ml|\.layers|"
            r"packwerk\.yml|\.packwerk\.yml|\.eslintrc-boundaries.*)$",
            f,
        )
    ]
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
        if re.search(
            r"(^|/)(\.coveragerc|codecov\.ya?ml|\.codecov\.ya?ml|coveralls|nyc\.config\.[cm]?js|\.nycrc(\.json)?|jest\.config\.[cm]?[jt]s|vitest\.config\.[cm]?[jt]s|vite\.config\.[cm]?[jt]s)$",
            f,
        ):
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
    raw_product = [f for f in raw_src if not non_product.search(f)]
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
            repo,
            files,
            fset,
            set(scripts.keys()) | ({"test"} if any(l in langs for l in ("go", "rust")) else set()),
            makefile_targets,
        ),
    }

    traced = trace_architecture_checks(repo, files, fset, ci_files)
    ff["agent_hooks"] = agent_hooks_detail(repo, files, fset)
    extra["code_hygiene"] = hygiene_signals(repo, files, fset, ci_files)
    extra["code_hygiene"]["knip_run"] = run_knip(repo) if knip else {"status": "not measured", "reason": "not run; pass --run-knip after the user allows it"}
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
        "repo_name": repo_identity(repo),
        "head_commit": (run_git(repo, ["rev-parse", "--short=12", "HEAD"]) or "").strip() or None,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "read_only_note": "This helper only reads files and git history. It does not modify files, run project code, or use the network.",
        "file_listing_method": listing,
        "files_total": len(files),
        "git": info,
        "tests": {
            "test_files": len(test_files),
            "test_file_examples": test_files[:15],
            "files_with_inline_tests": sorted(inline_tests)[:15],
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
            "sizes_including_generated": raw_size_summary,
            "most_changed_files": [
                dict({"path": f, "changes": n}, **({} if f in fset else {"deleted_since": True}))
                for f, n in sorted(churn.items(), key=lambda kv: (-kv[1], kv[0]))[:15]
            ],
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
        "delivery": dict(
            delivery_stats(commits, info),
            **({"source_only": source_only_commit_stats(commits, generated_set)} if commits else {}),
        ),
        "generated_files": generated_report,
        "agent_constraints": extra,
        "method": method,
    }
