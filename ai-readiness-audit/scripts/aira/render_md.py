"""ai-readiness-audit helper: render the report model as Markdown for engineers and agents."""

import re

ICON = {"green": "GREEN", "amber": "AMBER", "red": "RED"}


FENCE = chr(96) * 3


def plain(text):
    """Text from the audited repository, such as a file name, can't add markup or new lines to the report."""
    text = "".join(c if c.isprintable() else " " for c in str(text)).replace("`", "'")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\\[\]*|~!])", r"\\\1", text)


def fence(lang, text):
    lang = {"text": "", "make": "makefile"}.get(lang, lang)
    return "%s%s\n%s%s" % (FENCE, lang, text, FENCE)


def note(text, who="Claude's explanation of the measured data"):
    return "> **%s:** %s\n" % (who, text) if text else ""


def secrets_section(s):
    L = ["", "## Possible committed secrets", "", s["note"], ""]
    L += ["- %s: %s (%s)" % ("Likely" if r["likely"] else "Worth a look", plain(r["where"]), r["kind"]) for r in s["rows"]]
    if s["hidden"]:
        L.append("- and %d more in the JSON" % s["hidden"])
    if s["in_tests"]:
        L.append("- %d more in test files, usually made-up values" % s["in_tests"])
    return L


def render_md(m):
    L = [
        "# AI-readiness report: %s" % m["repo"],
        "",
        "_Commit %s (%s), %s files, %s commits analysed, helper %s. %s_"
        % (
            m["commit"] or "n/a",
            m["commit_date"] or "n/a",
            m["files_total"],
            m["commits_analyzed"],
            m["helper_version"],
            m["trust"],
        ),
        "",
        *(["**%s**" % m["note"], ""] if m.get("note") else []),
        "## One-page summary",
        "",
        "**Score: %s/100 (grade %s).** Enforcement score: %s/100 (the share of AI work checked by machines, not people)."
        % (m["score"], m["grade"], m["enforcement"]),
        "",
        m["verdict"],
        "",
    ]
    if m["summary_note"]:
        L += [note(m["summary_note"], "Claude's summary of the measured data")]
    L += ["| Question | Answer | What it means |", "| --- | --- | --- |"]
    for h in m["headlines"]:
        L.append("| %s | **%s** (%s) | %s |" % (h["question"], h["answer"], ICON[h["rag"]], h["plain"]))
    L += ["", "### Top 3 risks", ""]
    for i, r in enumerate(m["risks"], 1):
        L += [
            "%d. **%s**" % (i, r["risk"]),
            "   - Shipping speed: %s" % r["shipping_speed"],
            "   - Breakage: %s" % r["breakage"],
            "   - Evidence: %s (%s%s, check %s)"
            % (plain(r["evidence"]), r["area"], "" if r["score"] is None else ", %s/%s" % (r["score"], r["max"]), r["evidence_check_id"]),
        ]
    if not m["risks"]:
        L.append("No area scored below 3.")
    L += ["", "### Do these first", ""]
    L += ["%d. %s (%s)" % (i, plain(p["title"]), p["area"]) for i, p in enumerate(m["first"], 1)] or ["Nothing urgent: keep the current checks passing."]
    L += ["", "## Scores by area", "", "| Area | What it covers | Type | Score |", "| --- | --- | --- | --- |"]
    for a in m["areas"]:
        L.append("| %s | %s | %s | %s/%s |" % (a["name"], a["plain"], a.get("kind", ""), "n/a" if a["score"] is None else a["score"], a["max"]))
    L += [
        "",
        "%s of %s points. Guidance never counts as enforcement." % (m["points"], m["max_points"]),
        "",
        "## How this compares",
        "",
    ]
    L.append("- **%s (this report): %s/100**" % (m["repo"], m["score"]))
    L += ["- %s (%s): %s/100" % (b["name"], b["label"], b["score"]) for b in m["benchmarks"]]
    if m["benchmark_note"]:
        L += ["", "_%s_" % m["benchmark_note"]]
    L += secrets_section(m["secrets"])
    L += ["", "## Detailed findings for engineers", ""]
    for a in m["areas"]:
        L += [
            "### %s (%s): %s/%s" % (a["name"], a.get("kind", ""), "n/a" if a["score"] is None else a["score"], a["max"]),
            "",
        ]
        L += ["- [%s] %s (%s)" % ("x" if c["met"] else " ", c["evidence"], c["id"]) for c in a["checks"]]
        L += ["- Not measured: %s" % n for n in a.get("not_measured", []) if n]
        if a.get("explanation"):
            L += ["", note(a["explanation"])]
        L.append("")
    for sc in m["spot_checks"]:
        L.append(note("%s: %s" % (sc.get("area", ""), sc.get("note", "")), "Claude's spot-check (scores unchanged)"))
    L += [
        "## Fix plan with ready-to-paste fixes",
        "",
        "In order, enforcement first. Each fix comes from a fixed library keyed by check id, so it is the same every run.",
        "",
    ]
    for w, items in m["weeks"]:
        L += ["### %s" % w, ""]
        for p in items:
            L += [
                "#### %s (%s)" % (p["title"], p["check_id"]),
                "",
                "%s File: %s" % (p["gap"], p["file"]),
                "",
                fence(p["language"], p["snippet"]),
                "",
            ]
    if not m["plan"]:
        L += ["No failed checks. Keep the guards passing.", ""]
    for s in m["next_steps"]:
        L.append(note(s, "Claude's suggestion"))
    L += (
        ["## Not measured", ""]
        + ["- %s" % n for n in m["not_measured"]]
        + [
            "",
            "---",
            "",
            "%s: [bisongventures.com](%s) or [LinkedIn](%s)." % (m["cta"], m["cta_site"], m["cta_linkedin"]),
            "",
        ]
    )
    return "\n".join(L)
