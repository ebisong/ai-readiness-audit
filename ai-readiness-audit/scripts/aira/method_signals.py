"""ai-readiness-audit helper: method_signals."""

import os
import re
import statistics

from .citrace import ENFORCE_TOOLS
from .common import CODE_EXT, NON_PRODUCT_RE, ext, is_test, product_filter, read_text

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
        "adr_files": adrs[:60],
        "adr_count": len(adrs),
        "adrs_with_boundary_topics": per_adr,
        "boundary_related_adrs": boundary_adrs,
        "boundary_topics_covered": sorted(covered),
        "note": "Keyword signals only. Whether an ADR's boundary policy is sound is a judgment for a human reviewer.",
    }


def enforcement_signals(repo, files, fset, ff, scripts):
    cfg = list(ff.get("architecture_boundary_or_cycle_checks") or [])
    cmds = {}
    for k, v in scripts.items():
        if isinstance(v, str) and (
            re.search(ENFORCE_TOOLS, v) or re.search(r"(?i)arch(itecture)?[-_:]?(check|lint|test)|check[-_:]?(arch|boundaries|deps)", k)
        ):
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
    in_ci = bool(re.search(ENFORCE_TOOLS, ci_text)) or any(re.search(r"(?<![\w-])" + re.escape(n.split()[-1]) + r"(?![\w-])", ci_text) for n in cmd_names if n)
    hook_text = "\n".join((read_text(repo, h) or "") for h in (ff.get("pre_commit_hooks") or []) if h in fset)
    agent_gate_text = "\n".join((read_text(repo, h) or "") for h in (ff.get("agent_hooks_config") or []) if h.split(" ")[0] in fset)
    in_local_gate = bool(re.search(ENFORCE_TOOLS, hook_text + agent_gate_text)) or any(
        re.search(r"(?<![\w-])" + re.escape(n.split()[-1]) + r"(?![\w-])", hook_text + agent_gate_text) for n in cmd_names if n
    )
    traced = ff.get("_traced") or {}
    pr_hits = traced.get("architecture_checks_in_pr_ci") or []
    hook_hits = (traced.get("architecture_checks_in_git_hooks") or []) + (traced.get("architecture_checks_in_agent_hooks") or [])
    if pr_hits:
        in_ci = True
    if hook_hits:
        in_local_gate = True
    contract_files = [
        f for f in files if re.search(r"(?i)contract", os.path.basename(f)) and (is_test(f) or f.lower().endswith((".md", ".json", ".yaml", ".yml")))
    ]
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
            if re.search(r"(?i)pytest-socket|--disable-socket|socket|nock\.disableNetConnect|no-network|isolate", t) and re.search(
                r"(?i)socket|network|net", t
            ):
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
        if re.search(
            r"(?i)(arch|boundar|fitness|guard|lint|depcruise|dependency|import-?linter|contract).*(test|spec|check)|(test|spec).*(arch|boundar|fitness|guard)",
            os.path.basename(low),
        ) and (is_test(f) or "/tests/" in "/" + low or low.startswith("tests/")):
            proof.append(f)
        if re.search(r"(?i)violation|planted|forbidden|invalid|should[-_]fail|must[-_]fail|bad[-_]", low) and re.search(
            r"(?i)arch|boundar|fitness|guard|depcruise|lint|fixture", low
        ):
            planted.append(f)
    return {
        "tests_of_checks": sorted(set(proof))[:30],
        "planted_violation_fixtures": sorted(set(planted))[:30],
        "note": "File-name signals only. Whether each planted violation really fails its check is not measured (the audit does not run tests).",
    }


def context_size_signals(files, sizes, src_files):
    non_product = product_filter(src_files, sizes)
    dirs = set()
    depths = []
    for f in files:
        parts = f.split("/")[:-1]
        depths.append(len(parts))
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    top_level = sorted({f.split("/")[0] for f in files if "/" in f})
    product = sorted(sizes[f] for f in src_files if not non_product.search(f))
    n = len(product)

    def pct(p):
        return product[min(n - 1, int(p * (n - 1)))] if n else None

    over300 = [f for f in src_files if not non_product.search(f) and sizes[f] > 300]
    over500 = [f for f in src_files if not non_product.search(f) and sizes[f] > 500]
    return {
        "folders_total": len(dirs),
        "top_level_folders": top_level,
        "max_folder_depth": max(depths) if depths else 0,
        "median_folder_depth": statistics.median(depths) if depths else 0,
        "product_source_files": n,
        "lines_per_file": {
            "median": statistics.median(product) if n else None,
            "p75": pct(0.75),
            "p90": pct(0.9),
            "max": product[-1] if n else None,
        },
        "file_size_budgets": {"soft_budget_lines": 300, "hard_budget_lines": 500},
        "files_over_300_lines": len(over300),
        "files_over_500_lines": len(over500),
        "share_files_over_300_lines": round(len(over300) / n, 3) if n else None,
        "share_files_over_500_lines": round(len(over500) / n, 3) if n else None,
        "largest_product_files": [
            {"path": f, "lines": sizes[f]} for f in sorted((f for f in src_files if not non_product.search(f)), key=lambda f: (-sizes[f], f))[:10]
        ],
        "scripts_dir_counted_as_product": non_product is not NON_PRODUCT_RE,
        "note": "Size limits are about keeping an agent's context small ('have your lens and reduce the context'). They are not a measure of boundary correctness.",
    }
