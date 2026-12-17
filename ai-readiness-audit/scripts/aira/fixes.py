"""ai-readiness-audit helper: top risks and the fix plan, chosen deterministically from failed check ids.

The text and snippets come from fixed libraries (fix_library_*.py),
so the same failed checks always give the same plan.
"""

from .fix_library_arch import FIXES_ARCH
from .fix_library_env import FIXES_ENV
from .fix_library_gates import FIXES_GATES
from .fix_library_guidance import FIXES_GUIDANCE

FIXES = dict(FIXES_GATES, **FIXES_ARCH, **FIXES_ENV, **FIXES_GUIDANCE)


KIND_ORDER = {"enforcement": 0, "environment": 1, "process": 2, "context": 3, "guidance": 4}


AREA_ORDER = [
    "gates",
    "tests",
    "architecture_enforcement",
    "static_checks",
    "code_hygiene_guards",
    "guard_proof",
    "environment",
    "change_review",
    "context_size",
    "agent_harness",
    "boundary_policy",
    "specs_decisions",
]


# Plain-English risk per area: (headline, what it means for shipping speed, what it means for breakage).
RISKS = {
    "gates": (
        "Nothing automatic stands between an AI change and your main branch.",
        "Every change waits for someone to check it by hand, so reviews become the bottleneck.",
        "A change that breaks things can merge when the reviewer is busy or misses it.",
    ),
    "tests": (
        "Too little of the product is covered by tests (automated checks of behaviour).",
        "Engineers re-check behaviour by hand before each release, which slows every change.",
        "An AI edit can quietly break a feature customers use, and nobody finds out until they do.",
    ),
    "architecture_enforcement": (
        "No automatic check keeps the parts of the system separate.",
        "Parts become tangled, so each change touches more code and takes longer.",
        "An AI agent can wire parts together that should stay apart, and the damage spreads.",
    ),
    "static_checks": (
        "Basic automatic code checks (linting, formatting, strict types) are missing or not enforced.",
        "Reviewers spend time on mechanical mistakes instead of the actual change.",
        "Typos and wrong data shapes that a tool would catch in seconds can reach production.",
    ),
    "code_hygiene_guards": (
        "Nothing stops unused code, unused packages or overly complex functions from piling up.",
        "Every agent session adds a little clutter, and the codebase slowly gets harder and slower to change.",
        "Unused packages and copied code hide bugs and widen the security surface.",
    ),
    "guard_proof": (
        "The automatic checks have no tests of their own (no proof they catch what they should).",
        "Teams trust checks that may have quietly stopped working, and find out late.",
        "A broken guard lets the exact mistakes it was meant to stop go through.",
    ),
    "environment": (
        "The app can't be started the same way on every machine.",
        "A new engineer or AI agent loses hours rediscovering setup before doing real work.",
        "Agents test against a different setup than production, so problems slip through.",
    ),
    "change_review": (
        "Changes are large, so reviews are hard.",
        "Big changes wait longer for review and are harder to roll back.",
        "Mistakes hide in large diffs, especially AI-written ones.",
    ),
    "context_size": (
        "Some files are very large, which overloads an AI agent's working memory (its context).",
        "Agents read more code for every task, so they work slower and cost more.",
        "With too much in view, agents miss details and make edits in the wrong place.",
    ),
    "agent_harness": (
        "AI agents get no written job description or list of checks for this codebase.",
        "Agents guess the conventions, so engineers spend time correcting them.",
        "Agents skip the checks they were never told to run.",
    ),
    "boundary_policy": (
        "The rules for how the system's parts may depend on each other aren't written down.",
        "Every engineer and agent re-decides the same design questions.",
        "Agents undo design decisions they were never told about.",
    ),
    "specs_decisions": (
        "Intent (what the product should do and why) is thinly documented.",
        "Agents and new engineers ask more questions and redo work.",
        "Changes drift from what the product is meant to do.",
    ),
}


def top_risks(areas):
    """The three weakest areas (lowest score, then enforcement first), each with its first failed check."""
    weak = [a for a in areas if a["score"] is not None and a["score"] < 3 and a["key"] in RISKS and a.get("failed_checks")]
    weak.sort(key=lambda a: (a["score"], KIND_ORDER.get(a.get("kind"), 9), AREA_ORDER.index(a["key"])))
    out = []
    for a in weak[:3]:
        title, speed, breakage = RISKS[a["key"]]
        out.append(
            {
                "area_key": a["key"],
                "area": a["name"],
                "score": a["score"],
                "max": a["max"],
                "risk": title,
                "shipping_speed": speed,
                "breakage": breakage,
                "evidence_check_id": a["failed_checks"][0]["id"],
                "evidence": a["failed_checks"][0]["gap"],
            }
        )
    return out


def ecosystem(d):
    langs = d.get("agent_constraints", {}).get("languages_detected") or []
    for key, eco in (("javascript/typescript", "js"), ("python", "python"), ("go", "go")):
        if key in langs:
            return eco
    return "other"


def pick(entry, eco):
    """An entry is {"title", "any": variant} or has per-ecosystem variants "js", "python", "go"."""
    v = entry.get(eco) or entry.get("any") or entry.get("js")
    return {"file": v[0], "language": v[1], "snippet": v[2].strip("\n") + "\n"}


def fix_plan(gaps, d):
    eco = ecosystem(d)
    plan, seen = [], set()
    for g in gaps:
        cid = g["check_id"]
        if cid in seen or cid not in FIXES:
            continue
        seen.add(cid)
        entry = FIXES[cid]
        item = {
            "check_id": cid,
            "area": g["area"],
            "area_key": g["area_key"],
            "kind": g["kind"],
            "gap": g["gap"],
            "title": entry["title"],
            "ecosystem": eco,
        }
        item.update(pick(entry, eco))
        plan.append(item)
    return plan
