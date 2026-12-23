"""ai-readiness-audit helper: the top risks, ranked by consequence (docs/adr/0003).

Problems measured in this repository come first, most harmful first. Missing tools fill the remaining places.
"""

from .fixes import AREA_ORDER, KIND_ORDER, RISKS

NO_TESTS = (
    "There are no automated tests, so nothing checks that the product still works after a change.",
    "Every change has to be checked by hand, however fast the code gets written.",
    "An AI edit can break a feature customers use, and customers will find it first.",
)
TESTS_NOT_RUN = (
    "Tests exist, but nothing runs them automatically when code changes.",
    "Someone has to remember to run the tests, then report the result by hand.",
    "A change that breaks a test can still merge, because nobody saw it fail.",
)
SECRET_KEYS = (
    "Something that looks like a secret key is saved in the code.",
    "If it's real, the team has to stop and replace it everywhere it's used.",
    "Anyone who can read the code could use it to reach your systems or data.",
)
SECRET_FILES = (
    "Settings or key files that look private are saved in the code.",
    "If the values are real, the team has to stop and replace them everywhere they're used.",
    "Anyone who can read the code could use them to reach your systems or data.",
)
SOFT_GATES = (
    "Some automatic checks can fail without stopping the change.",
    "Teams learn to ignore a failing check, then lose time finding out which failures matter.",
    "A check can catch a real problem and the change still goes through.",
)
HOTSPOT = (
    "A very large file keeps being changed, so a lot of the work runs through one place.",
    "People and AI agents have to read all of it for each change, and they get in each other's way.",
    "A mistake in this file can affect many features at once.",
)
# A file is a hotspot when it is over the hard size budget and changes this often.
HOTSPOT_LINES = 500
HOTSPOT_CHANGES = 5
HOTSPOT_SHARE = 0.02
# The check fails above 5%, but it is only a top risk when large commits are a habit.
LARGE_COMMIT_SHARE = 0.15


def _risk(area, check_id, text, evidence, first_step=None):
    title, speed, breakage = text
    return {
        "area_key": area["key"],
        "area": area["name"],
        "score": area["score"],
        "max": area["max"],
        "risk": title,
        "shipping_speed": speed,
        "breakage": breakage,
        "evidence_check_id": check_id,
        "evidence": evidence,
        "first_step": first_step,
    }


def _paths(hits, limit=3):
    names = sorted(set(h["path"] for h in hits))
    more = len(names) - limit
    return ", ".join(names[:limit]) + (" and %d more" % more if more > 0 else "")


def _secret_risk(d, files):
    hits = [h for h in d["code_health"]["possible_committed_secrets"] if h["confidence"] == "likely" and (h["line"] is None) == files]
    if not hits:
        return None
    area = {"key": "possible_secrets", "name": "Possible committed secrets", "score": None, "max": None}
    text, check_id = (SECRET_FILES, "secrets.files") if files else (SECRET_KEYS, "secrets.keys")
    return _risk(area, check_id, text, "Found by pattern, not confirmed: %s." % _paths(hits), "Open the flagged files and replace any real key")


def _hotspot(d):
    window = d["hotspots"]["history_window_commits"]
    for h in d["hotspots"]["top_risk_files"]:
        changes = h["changes_in_window"]
        if h["lines"] > HOTSPOT_LINES and changes >= max(HOTSPOT_CHANGES, HOTSPOT_SHARE * window):
            return h
    return None


def measured_risks(d, areas):
    """Problems this repository really has, in a fixed order from most to least harmful."""
    by_key = {a["key"]: a for a in areas}
    gap = {f["id"]: f["gap"] for a in areas for f in a.get("failed_checks", [])}
    T = d["tests"]
    out = []

    def add(area_key, check_id, text=None, evidence=None):
        out.append(_risk(by_key[area_key], check_id, text or RISKS[area_key], evidence or gap[check_id]))

    if "tests.files" in gap and T["source_code_files"]:
        add("tests", "tests.files", NO_TESTS, "No test files were found next to %d source files." % T["source_code_files"])
    out.append(_secret_risk(d, files=False))
    if "gates.ci" in gap:
        add("gates", "gates.ci")
    elif "tests.ci" in gap and "tests.files" not in gap:
        add("tests", "tests.ci", TESTS_NOT_RUN, "%d files with tests were found, but no CI file runs them." % T["test_files"])
    elif "gates.ci_on_pr" in gap:
        add("gates", "gates.ci_on_pr")
    out.append(_secret_risk(d, files=True))
    soft = d["agent_constraints"]["ci_gates"]["allowed_to_fail_gate_steps"]
    if soft:
        where = ", ".join(e["location"] for e in soft[:3])
        add("gates", "gates.no_soft_fail", SOFT_GATES, "Steps allowed to fail: %d. First ones: %s." % (len(soft), where))
    if "tests.ratio" in gap and "tests.files" not in gap:
        add("tests", "tests.ratio", None, "%d lines of tests for %d lines of product code." % (T["test_lines"], T["source_lines"]))
    h = _hotspot(d)
    if h:
        seen = (h["path"], h["lines"], h["changes_in_window"], d["hotspots"]["history_window_commits"])
        evidence = "%s has %d lines and changed in %d of the last %d commits." % seen
        out.append(_risk(by_key["context_size"], "context.hotspot", HOTSPOT, evidence, "Split %s into smaller files" % h["path"]))
    if "review.large_commits" in gap:
        share = (d["delivery"].get("source_only") or d["delivery"])["share_commits_over_500_lines"]
        if share >= LARGE_COMMIT_SHARE:
            add("change_review", "review.large_commits", None, "%d%% of recent commits change more than 500 lines." % round(100 * share))
    return [r for r in out if r]


def missing_guard_risks(areas):
    """The weakest areas (lowest score, then enforcement first), each with its first failed check."""
    weak = [a for a in areas if a["score"] is not None and a["score"] < 3 and a["key"] in RISKS and a.get("failed_checks")]
    weak.sort(key=lambda a: (a["score"], KIND_ORDER.get(a.get("kind"), 9), AREA_ORDER.index(a["key"])))
    no_guard = any(f["id"] == "arch.check_exists" for a in areas for f in a.get("failed_checks", []))
    return [_risk(a, a["failed_checks"][0]["id"], RISKS[a["key"]], a["failed_checks"][0]["gap"]) for a in weak if not (no_guard and a["key"] == "guard_proof")]


def top_risks(d, areas, limit=3):
    # With no source files there is nothing to test, so missing tests are not a risk.
    out, seen = [], set() if d["tests"]["source_code_files"] else {"tests"}
    for r in measured_risks(d, areas) + missing_guard_risks(areas):
        # One risk per area, so three places never go to one problem.
        if r["area_key"] not in seen:
            seen.add(r["area_key"])
            out.append(r)
    return out[:limit]
