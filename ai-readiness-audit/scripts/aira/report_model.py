"""ai-readiness-audit helper: the report model shared by the HTML and Markdown renderers.

Everything here is derived from the measured JSON and fixed text, so the same input gives the same report.
Claude's written explanations (optional) are carried through unchanged and always labelled as such.
"""

import json
import os

TRUST_LINE = "Runs entirely on your machine. No code leaves it."


CTA_TEXT = "Want a second opinion? Send me your report and I'll do a free 15-minute review"


CTA_SITE = "https://bisongventures.com"


CTA_LINKEDIN = "https://www.linkedin.com/in/ebanbisong/"


RAG = {"yes": "green", "partial": "amber", "not tested": "amber", "no": "red"}


HEADLINES = [
    (
        "Do your AI agents know their job and how to check their own work?",
        {
            "yes": "Yes. Agents get written instructions, role briefs (a short job description per agent role) and the commands that check their work.",
            "partial": "Partly. Some agent instructions exist, but role briefs, the commands that check the work, or the tests themselves are missing.",
            "no": "No. Agents get no repo-specific instructions, so they guess how this codebase works.",
        },
    ),
    (
        "Can the app be started the same way on any machine?",
        {
            "not tested": "Not tested. Setup files were found, but this audit never starts the app. Ask an engineer to start it from a fresh copy of the code.",
            "partial": "Not fully, and not tested. Some setup files are missing, and this audit never starts the app.",
            "no": "No. Nothing in the repo shows how to start the app.",
        },
    ),
    (
        "Do automatic checks run on every change (CI)?",
        {
            "yes": "Yes. CI (continuous integration: checks that run on every change) runs and must pass.",
            "partial": "Partly. CI (continuous integration: checks that run on every change) exists. Whether it must pass before a merge is a GitHub setting this audit can't see.",
            "no": "No. Nothing checks changes automatically, so every check depends on a person.",
        },
    ),
]


VERDICT = {
    "A": "AI agents here work inside strong automatic guard rails. Keep them that way.",
    "B": "Most AI work is checked automatically. A few gaps let mistakes through.",
    "C": "Some AI work is checked automatically, but important gaps are left to people.",
    "D": "Important parts of an AI agent's work here are checked only by people, if at all.",
    "F": "Almost nothing automatic stops an AI agent from breaking things here.",
}


AREA_PLAIN = {
    "agent_harness": "Written instructions and role briefs for AI agents.",
    "boundary_policy": "Written rules (ADRs: short decision records) for how the system's parts may depend on each other.",
    "architecture_enforcement": "An automatic check that fails when code breaks those rules.",
    "guard_proof": "Tests proving the automatic checks really catch violations.",
    "tests": "Automated tests an agent can run, and that CI runs.",
    "static_checks": "Linters (style and bug-pattern checkers), formatters and strict type checks.",
    "code_hygiene_guards": "Checks that fail when unused code, unused packages, copies or overly complex code are added.",
    "gates": "Checks that run before a commit (hooks) and on every pull request (CI), and can't be skipped.",
    "environment": "Files that help start the app the same way on any machine. This audit never starts the app.",
    "context_size": "Small files and a clear folder layout, so an agent reads less to make a change.",
    "specs_decisions": "README, decision records and templates that pin down intent.",
    "change_review": "Small commits linked to reviewed pull requests.",
}


def load_json(path):
    with open(path) as fh:
        return json.load(fh)


def load_benchmarks(skill_dir):
    p = os.path.join(skill_dir, "benchmarks.json")
    return load_json(p) if os.path.exists(p) else {"benchmarks": []}


def secrets_view(d, limit=20):
    """Paths and line numbers of possible secrets, likely ones first. The JSON never holds a value."""
    hits = d["code_health"]["possible_committed_secrets"]
    rows = []
    for h in hits[:limit]:
        where = h["path"] + (":%d" % h["line"] if h["line"] else "")
        rows.append({"where": where, "kind": h["kind"] + (", in a test file" if h["in_test_file"] else ""), "likely": h["confidence"] == "likely"})
    return {
        "rows": rows,
        "hidden": len(hits) - len(rows),
        "note": "Found by pattern, so some may be false alarms. Values are never shown."
        if hits
        else "None found by pattern. That is not proof there are none.",
    }


def not_measured_list(d):
    items = set(n for a in d["scores"]["areas"] for n in a.get("not_measured", []) if n)
    flow = d.get("flow") or {}
    if flow.get("status") == "not measured":
        items.add("Where pull request time goes: %s." % flow["reason"])
    return sorted(items)


def build_model(d, explanations=None, benchmarks=None, note=None):
    s = d["scores"]
    ex = explanations or {}
    headlines = []
    for (plain_q, answers), h in zip(HEADLINES, s["headline_questions"]):
        headlines.append(
            {
                "question": plain_q,
                "original_question": h["question"],
                "answer": h["answer"],
                "rag": RAG.get(h["answer"], "amber"),
                "plain": answers.get(h["answer"], ""),
            }
        )
    areas = []
    for a in s["areas"]:
        areas.append(dict(a, plain=AREA_PLAIN.get(a["key"], ""), explanation=(ex.get("areas") or {}).get(a["key"])))
    plan = s.get("fix_plan", [])
    weeks = [("Week 1", plan[0:3]), ("Week 2", plan[3:6]), ("Week 3", plan[6:9]), ("Week 4 and later", plan[9:])]
    first = []
    for r in s.get("top_risks", []):
        item = next((p for p in plan if p["check_id"] == r["evidence_check_id"]), None)
        if r.get("first_step"):
            item = {"check_id": r["evidence_check_id"], "title": r["first_step"], "area": r["area"]}
        if item:
            first.append(item)
    first = first or plan[:3]
    repo = d.get("repo_name") or os.path.basename(d.get("repo_path", "")) or "this repository"
    bench = [b for b in (benchmarks or {}).get("benchmarks", []) if b.get("score") is not None and b.get("name") != repo]
    return {
        "repo": repo,
        "note": note,
        "commit": d.get("head_commit"),
        "commit_date": (d.get("git") or {}).get("newest_commit_date"),
        "helper_version": d.get("helper_version"),
        "files_total": d.get("files_total"),
        "commits_analyzed": (d.get("git") or {}).get("commits_analyzed"),
        "score": s["overall_score_out_of_100"],
        "grade": s["grade"],
        "enforcement": s["enforcement_score_out_of_100"],
        "points": s["total_points"],
        "max_points": s["max_points"],
        "verdict": " ".join(filter(None, [VERDICT.get(s["grade"] or "", ""), s.get("grade_cap_reason")])),
        "headlines": headlines,
        "risks": s.get("top_risks", []),
        "areas": areas,
        "secrets": secrets_view(d),
        "flow": d.get("flow"),
        "plan": plan,
        "first": first,
        "weeks": [(w, items) for w, items in weeks if items],
        "not_measured": not_measured_list(d),
        "benchmarks": bench,
        "benchmark_note": (benchmarks or {}).get("note", ""),
        "summary_note": ex.get("summary"),
        "spot_checks": ex.get("spot_checks") or [],
        "next_steps": ex.get("next_steps") or [],
        "trust": TRUST_LINE,
        "cta": CTA_TEXT,
        "cta_site": CTA_SITE,
        "cta_linkedin": CTA_LINKEDIN,
    }
