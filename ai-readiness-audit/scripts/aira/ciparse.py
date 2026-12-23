"""ai-readiness-audit helper: ciparse."""

import json
import os
import re

from .common import read_text
from .workflows import workflow_steps


def parse_ci_gates(repo, ci_files):
    gates = {
        "ci_files": ci_files,
        "runs_on_pull_request": False,
        "continue_on_error": [],
        "allow_failure": [],
        "skip_markers": [],
        "pull_request_target": False,
    }
    for f in ci_files:
        t = read_text(repo, f) or ""
        if f.startswith(".github/"):
            if (
                re.search(r"(?m)^[ \t]*pull_request\s*:", t)
                or re.search(r"(?m)^on\s*:\s*(\[[^\]]*pull_request|pull_request\s*$)", t)
                or re.search(r"(?m)^[ \t]*-\s*pull_request\s*$", t)
            ):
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


# ---------------------------------------------------------------- tracing CI and hooks
GATE_CMD_RE = re.compile(
    r"(?i)(\btests?\b|\btest[:\-_]|pytest|vitest|jest|mocha|lint|eslint|biome|oxlint|ruff|typecheck|type-check|"
    r"\btsc\b|mypy|pyright|\bbuild\b|\barch\b|arch:|depcruise|dependency-cruiser|knip|\bcheck\b|check[:\-_]|verify|boundaries|ports)"
)


CACHE_CMD_RE = re.compile(r"\bgh (actions-)?cache (delete|list)\b(?:\$\{\{(?:(?!\$\{\{).)*?\}\}|(?!\$\(|[<>]\()[^|&;`\n])*")


REPORT_RE = re.compile(
    r"(?i)(comment|issue|report|summary|notify|notification|slack|upload|artifact|annotat|badge|label|publish|"
    r"post[- ]|deploy|release|status[- ]update|coverage[- ]report)"
)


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


def _makefile_rules(repo, fset):
    for mf in ("Makefile", "makefile", "GNUmakefile", "justfile", "Justfile"):
        if mf in fset:
            t = read_text(repo, mf) or ""
            for m in re.finditer(r"(?m)^([A-Za-z0-9_./\-]+)\s*:([^=\n]*)(?:\n((?:[ \t]+[^\n]*\n?)*))", t):
                yield m.groups()


def makefile_recipes(repo, fset):
    out = {}
    for target, _, body in _makefile_rules(repo, fset):
        out[target] = body or out.get(target, "")
    return out


def makefile_default(repo, fset):
    """The target that make runs when none is named: .DEFAULT_GOAL, or the first target."""
    for mf in ("GNUmakefile", "makefile", "Makefile", "justfile", "Justfile"):
        if mf in fset:
            goal = re.search(r"(?m)^\.DEFAULT_GOAL[ \t]*[:?]?=[ \t]*(\S+)", read_text(repo, mf) or "")
            names = [target for target, _, _ in _makefile_rules(repo, {mf}) if not target.startswith(".")]
            return goal.group(1) if goal else (names or [""])[0]
    return ""


def makefile_prerequisites(repo, fset):
    # Make combines the prerequisites of every rule for the same target.
    out = {}
    for target, needs, _ in _makefile_rules(repo, fset):
        out.setdefault(target, []).extend(needs.split("#")[0].split())
    return out


def classify_allow_failure(repo, ci_files):
    gate, info = [], []
    for wf in ci_files:
        text = read_text(repo, wf) or ""
        if not wf.startswith(".github/workflows/"):
            for i, ln in enumerate(text.splitlines(), 1):
                if re.search(r"allow_failure\s*:\s*true|continue-on-error\s*:\s*true", ln):
                    info.append(
                        {
                            "location": "%s:%d" % (wf, i),
                            "step": None,
                            "reason": "non-GitHub CI; step type not classified",
                        }
                    )
            continue
        for st in workflow_steps(wf, text):
            if not (st["continue_on_error"] or st["allow_failure"]):
                continue
            desc = (st["name"] or "") + "\n" + st["run"]
            loc = "%s:%d" % (wf, st.get("flag_line", st["line"]))
            entry = {
                "location": loc,
                "job": st["job"],
                "step": st["name"] or None,
                "flag": "continue-on-error" if st["continue_on_error"] else "allow_failure",
            }
            run_wo_read = "\n".join(l for l in st["run"].splitlines() if not re.match(r"^\s*read\b", l))
            # Clearing a cache checks nothing, whatever the cache is called. Anything else on the line still counts.
            run_wo_read = CACHE_CMD_RE.sub("", run_wo_read)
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
            for ln in st["run"].splitlines():
                if not re.search(r"\|\|\s*(true|:)|--passWithNoTests", ln):
                    continue
                entry = {
                    "location": "%s (step at line %d)" % (wf, st["line"]),
                    "job": st["job"],
                    "step": st["name"] or None,
                    "flag": "|| true / --passWithNoTests",
                }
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
