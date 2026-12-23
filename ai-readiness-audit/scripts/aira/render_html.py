"""ai-readiness-audit helper: render the report model as one self-contained, offline HTML page."""

from html import escape

from .render_css import CSS
from .render_flow import flow_html

C = 2 * 3.14159265 * 54  # dial circumference


def e(x):
    return escape("" if x is None else str(x))


def dial(m):
    pct = m["score"] or 0
    dash = "%.1f %.1f" % (C * pct / 100.0, C)
    return (
        '<svg viewBox="0 0 140 140" role="img" aria-label="Score %s out of 100, grade %s">'
        '<circle cx="70" cy="70" r="54" fill="none" stroke="#e8ecf5" stroke-width="14"/>'
        '<circle cx="70" cy="70" r="54" fill="none" stroke="#5980e6" stroke-width="14" stroke-linecap="round" '
        'stroke-dasharray="%s" transform="rotate(-90 70 70)"/>'
        '<text x="70" y="70" text-anchor="middle" font-size="34" font-weight="700" fill="#13243b">%s</text>'
        '<text x="70" y="92" text-anchor="middle" font-size="13" fill="#5b6578">grade %s</text></svg>'
    ) % (e(m["score"]), e(m["grade"]), dash, e(m["score"]), e(m["grade"]))


def claude_note(text, who="Claude's explanation of the measured data"):
    if not text:
        return ""
    return '<div class="claude"><span class="who">%s</span>%s</div>' % (e(who), e(text))


def onepager(m):
    qs = "".join(
        '<div class="q"><span class="pill %s">%s</span><div><b>%s</b>%s<br><small>Audit question: %s</small></div></div>'
        % (h["rag"], e(h["answer"]), e(h["question"]), e(h["plain"]), e(h["original_question"]))
        for h in m["headlines"]
    )
    risks = (
        "".join(
            '<div class="risk"><h4>%d. %s</h4><p><span class="lbl">Shipping speed:</span> %s</p>'
            '<p><span class="lbl">Breakage:</span> %s</p><p class="kind">Evidence: %s (%s%s)</p></div>'
            % (
                i + 1,
                e(r["risk"]),
                e(r["shipping_speed"]),
                e(r["breakage"]),
                e(r["evidence"]),
                e(r["area"]),
                "" if r["score"] is None else ", %s/%s" % (r["score"], r["max"]),
            )
            for i, r in enumerate(m["risks"])
        )
        or "<p>No area scored below 3.</p>"
    )
    first = "".join("<li>%s <span class='kind'>(%s)</span></li>" % (e(p["title"]), e(p["area"])) for p in m["first"])
    return """<section class="onepager-section"><h2>One-page summary</h2>
<p class="sub">For founders and CEOs. Plain words; every number comes from the measuring script.</p>
<div class="onepager"><div class="dial">%s<div class="enf">Enforcement score <b>%s</b>/100<br>
<span class="kind">share of AI work checked by machines, not people</span></div></div>
<div><p class="verdict">%s</p>%s%s</div></div>
<h3>Top 3 risks</h3><div class="risks">%s</div>
<h3>Do these first</h3><ol class="first">%s</ol></section>""" % (
        dial(m),
        e(m["enforcement"]),
        e(m["verdict"]),
        claude_note(m["summary_note"], "Claude's summary of the measured data"),
        qs,
        risks,
        first or "<li>Nothing urgent: keep the current checks passing.</li>",
    )


def area_table(m):
    rows = "".join(
        '<tr><td><b>%s</b><br><span class="kind">%s</span></td><td class="kind">%s</td><td class="score">%s/%s'
        '<span class="bar"><i style="width:%d%%"></i></span></td></tr>'
        % (
            e(a["name"]),
            e(a["plain"]),
            e(a.get("kind")),
            "n/a" if a["score"] is None else a["score"],
            a["max"],
            0 if a["score"] is None else round(100 * a["score"] / a["max"]),
        )
        for a in m["areas"]
    )
    return (
        '<section><h2>Scores by area</h2><p class="sub">%s areas, 0 to 3 each, %s of %s points. Guidance never counts as enforcement.</p>'
        "<table><tr><th>Area</th><th>Type</th><th>Score</th></tr>%s</table></section>"
    ) % (len(m["areas"]), m["points"], m["max_points"], rows)


def compare(m):
    rows = [
        '<div class="row me"><div>%s <span class="note">this report</span></div><div class="track"><div class="fill" style="width:%s%%"></div></div><div>%s</div></div>'
        % (e(m["repo"]), m["score"] or 0, e(m["score"]))
    ]
    for b in m["benchmarks"]:
        rows.append(
            '<div class="row"><div>%s <span class="note">%s</span></div><div class="track"><div class="fill" style="width:%s%%"></div></div><div>%s</div></div>'
            % (e(b["name"]), e(b["label"]), b["score"], e(b["score"]))
        )
    return '<section class="compare"><h2>How this compares</h2><p class="sub">%s</p>%s</section>' % (
        e(m["benchmark_note"]),
        "".join(rows),
    )


def fix_plan_section(m):
    if not m["plan"]:
        return "<section><h2>Fix plan</h2><p>No failed checks. Keep the guards passing.</p></section>"
    out = [
        '<section><h2>Fix plan with ready-to-paste fixes</h2><p class="sub">In order: enforcement first. Each fix comes from a fixed library keyed by check id, so it is the same every run. Adjust paths to your repo.</p>'
    ]
    for w, items in m["weeks"]:
        out.append("<h3>%s</h3>" % e(w))
        for p in items:
            out.append(
                '<details><summary>%s<span class="cid">%s</span></summary><p>%s <span class="kind">(%s)</span></p>'
                '<div class="file">%s</div><pre><code>%s</code></pre></details>'
                % (e(p["title"]), e(p["check_id"]), e(p["gap"]), e(p["area"]), e(p["file"]), e(p["snippet"]))
            )
    out.append("</section>")
    return "".join(out)


def secrets_section(s):
    rows = ["<li><b>%s</b>: <code>%s</code> (%s)</li>" % ("Likely" if r["likely"] else "Worth a look", e(r["where"]), e(r["kind"])) for r in s["rows"]]
    if s["hidden"]:
        rows.append("<li>and %d more in the JSON</li>" % s["hidden"])
    return '<section><h2>Possible committed secrets</h2><p class="sub">%s</p><ul>%s</ul></section>' % (e(s["note"]), "".join(rows))


def findings(m):
    out = ['<section><h2>Detailed findings for engineers</h2><p class="sub">Each check, whether it was met, and the evidence the script found.</p>']
    for a in m["areas"]:
        checks = "".join(
            '<li><span class="%s">%s</span> %s <span class="cid kind">%s</span></li>'
            % ("met" if c["met"] else "unmet", "met" if c["met"] else "not met", e(c["evidence"]), e(c["id"]))
            for c in a["checks"]
        )
        nm = "".join("<li>Not measured: %s</li>" % e(n) for n in a.get("not_measured", []) if n)
        out.append(
            "<details><summary>%s: %s/%s</summary><ul>%s</ul>%s%s</details>"
            % (
                e(a["name"]),
                "n/a" if a["score"] is None else a["score"],
                a["max"],
                checks,
                '<ul class="nm">%s</ul>' % nm if nm else "",
                claude_note(a.get("explanation")),
            )
        )
    for sc in m["spot_checks"]:
        out.append(
            claude_note(
                "%s: %s" % (sc.get("area", ""), sc.get("note", "")),
                "Claude's spot-check against the repository (scores unchanged)",
            )
        )
    out.append("</section>")
    return "".join(out)


def not_measured_section(m):
    if not m["not_measured"]:
        return ""
    return '<section><h2>Not measured</h2><ul class="nm">%s</ul></section>' % "".join("<li>%s</li>" % e(n) for n in m["not_measured"])


def render_html(m):
    meta = "%s &middot; commit %s (%s) &middot; %s files &middot; %s commits analysed &middot; helper %s" % (
        e(m["repo"]),
        e(m["commit"] or "n/a"),
        e(m["commit_date"] or "n/a"),
        e(m["files_total"]),
        e(m["commits_analyzed"]),
        e(m["helper_version"]),
    )
    body = "".join(
        [onepager(m), flow_html(m["flow"]), area_table(m), fix_plan_section(m), compare(m), secrets_section(m["secrets"]), findings(m), not_measured_section(m)]
    )
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI readiness report: %s</title><style>%s</style></head><body>
<header class="hero"><div class="wrap"><div class="top"><span class="tag">/ai-readiness-audit</span>
<button class="print" onclick="document.querySelectorAll('details').forEach(function(d){d.open=true});window.print()">Print / save as PDF</button></div>
<h1>AI Readiness <span>Report</span></h1><div class="meta">%s</div>%s<div class="trust">%s</div></div></header>
<main class="wrap">%s</main>
<footer><div class="wrap"><div class="cta">%s</div>
<a href="%s">bisongventures.com</a> &middot; <a href="%s">LinkedIn: Eban Bisong</a>
<p class="kind" style="color:#b8c4dc">%s The scores come from a deterministic script; Claude only explains them.</p></div></footer>
<script>window.addEventListener("beforeprint",function(){document.querySelectorAll("details").forEach(function(d){d.open=true})});</script>
</body></html>
""" % (
        e(m["repo"]),
        CSS,
        meta,
        '<div class="meta"><b>%s</b></div>' % e(m["note"]) if m.get("note") else "",
        e(m["trust"]),
        body,
        e(m["cta"]),
        e(m["cta_site"]),
        e(m["cta_linkedin"]),
        e(m["trust"]),
    )
