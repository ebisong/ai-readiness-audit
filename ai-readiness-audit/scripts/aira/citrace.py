"""ai-readiness-audit helper: citrace."""

import os
import re

from .agent_hooks import agent_hook_files_list
from .ciparse import load_package_scripts, makefile_recipes
from .common import read_text
from .workflows import workflow_steps, workflow_triggers

ENFORCE_TOOLS = r"(?i)dependency-cruiser|depcruise|import-linter|lint-imports|archunit|deptrac|eslint-plugin-boundaries|boundaries/|import/no-cycle|madge .*--circular|madge.*circular|go-arch-lint|packwerk|pytestarch|tach\b"


LOCAL_FILE_RE = re.compile(r"(?:^|[\s'\"=(])((?:\./)?(?:[\w.\-]+/)*[\w.\-]+\.(?:mjs|cjs|js|ts|mts|cts|py|sh|bash|rb))(?=$|[\s'\"),;])")


PM_RUN_RE = re.compile(r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+|run-script\s+)?([A-Za-z0-9:_\-.]+)")


PM_SKIP = {
    "install",
    "ci",
    "i",
    "add",
    "exec",
    "dlx",
    "x",
    "npx",
    "create",
    "init",
    "publish",
    "audit",
    "outdated",
    "why",
    "ls",
    "list",
    "info",
    "config",
    "cache",
    "link",
    "remove",
    "update",
    "upgrade",
    "dedupe",
    "store",
    "pkg",
    "version",
    "set",
    "get",
    "workspace",
    "workspaces",
    "filter",
    "-r",
    "recursive",
}


ARCH_NAME_RE = re.compile(
    r"(?i)(arch(?!ive)|boundar|\bports?\b|ports[-_.]|[-_.]ports|layers?[-_.]|[-_.]layers?\b|depcruise|dependency-cruiser|"
    r"import-?linter|fitness|import[-_]rules)"
)


ARCH_CONTENT_RE = re.compile(
    r"(?i)(no-restricted-imports|import/no-cycle|boundaries/|eslint-plugin-boundaries|dependency-cruiser|depcruise|"
    r"import-linter|archunit|\bports/[\w-]+|boundary|boundaries|architecture (check|rule)|layer(ing)? (rule|violation)|"
    r"dependency direction|forbidden import)"
)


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
            if (
                re.search(r"rules\s*:\s*\{", text)
                and re.search(r"(?i)(create\s*\(|context\.report|createRule)", text)
                and re.search(r"(?i)import|require|process|network|spawn|fetch|boundar|port|layer|adapter", text)
            ):
                reasons.append("defines custom lint rules about imports, boundaries or external access")
            if reasons:
                hits.append((target, "; ".join(reasons)))
            # follow files/scripts referenced inside it (e.g. a shell wrapper)
            if target.endswith((".sh", ".bash")) or depth < 3:
                inner = "\n".join(l for l in text.splitlines() if LOCAL_FILE_RE.search(l) or PM_RUN_RE.search(l))
                if inner:
                    h, _ = trace_command(
                        repo,
                        fset,
                        inner,
                        scripts,
                        recipes,
                        os.path.dirname(target) if target.endswith((".sh", ".bash")) else "",
                        depth + 1,
                        seen,
                        chain,
                    )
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
                results.append(
                    {
                        "ci_file": wf,
                        "job": None,
                        "step": None,
                        "line": None,
                        "triggers": trig,
                        "gates_pull_requests": bool(trig),
                        "schedule_only": False,
                        "check_sources": [{"source": h[0], "reason": h[1]} for h in hits],
                        "resolved": chain[:10],
                    }
                )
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
                results.append(
                    {
                        "ci_file": wf,
                        "job": st["job"],
                        "step": st["name"] or None,
                        "line": st["line"],
                        "triggers": trig,
                        "gates_pull_requests": gates_pr,
                        "schedule_only": schedule_only,
                        "check_sources": [{"source": h[0], "reason": h[1]} for h in hits],
                        "resolved": chain[:10],
                    }
                )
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
            hook_results.append(
                {
                    "hook_file": hf,
                    "check_sources": [{"source": h[0], "reason": h[1]} for h in hits],
                    "resolved": chain[:10],
                }
            )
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
