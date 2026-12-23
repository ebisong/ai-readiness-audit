"""ai-readiness-audit helper: the "What is slowing you down" section, for both reports."""

from html import escape

HEADING = "What is slowing you down"
LIMITS = (
    "Clock hours, nights and weekends included. Work before a pull request opens is not measured. "
    "Check time counts the last commit only. A rebase resets commit times, so it can look like rework. This never changes a score."
)


def _hours(h):
    minutes = round(h * 60)
    if minutes < 60:
        return "%d minutes" % minutes
    return "%.1f hours" % h if h < 48 else "%.1f days" % (h / 24)


def _facts(f):
    text = "The %d merged pull requests measured were opened %s to %s. Half merged within %s. A person other than the author reviewed %d of them." % (
        f["pull_requests"],
        f["first_opened"],
        f["last_opened"],
        _hours(f["median_hours_to_merge"]),
        f["reviewed_by_a_person"],
    )
    if f["small_changes"]:
        text += " Of %d small changes (%d lines or fewer), %d touched %d or more files." % (
            f["small_changes"],
            f["small_change_lines"],
            f["small_changes_touching_many_files"],
            f["many_files"],
        )
    if f["with_untimed_checks"]:
        text += " %d pull requests had checks that report no times, so waiting for those shows up under another heading." % f["with_untimed_checks"]
    if f["partly_read"]:
        text += " %d pull requests had more activity than the audit reads, so part of their history is missing." % f["partly_read"]
    skipped = "The slowest %d are left out of the split below" % f["slowest_left_out"]
    if f["dependency_updates_left_out"]:
        skipped += ", and %d dependency-bot updates are not counted at all" % f["dependency_updates_left_out"]
    return "%s %s." % (text, skipped)


def _measured(flow):
    return bool(flow) and flow.get("status") == "measured"


def flow_md(flow, fence):
    if not _measured(flow):
        return []
    up = flow["hold_up"]
    L = ["", "## %s" % HEADING, "", "**%s**" % up["title"], "", _facts(flow), "", "| Where the time goes | Share |", "| --- | --- |"]
    L += ["| %s | %d%% |" % (s["label"], round(100 * s["share"])) for s in flow["stages"]]
    if up["fix"]:
        L += ["", "**Fix this first:** %s. File: %s" % (up["fix"]["title"], up["fix"]["file"]), "", fence(up["fix"]["language"], up["fix"]["snippet"])]
    return L + ["", "_%s_" % LIMITS]


def flow_html(flow):
    if not _measured(flow):
        return ""
    up = flow["hold_up"]
    rows = "".join(
        '<div class="row%s"><div>%s</div><div class="track"><div class="fill" style="width:%s%%"></div></div><div>%d%%</div></div>'
        % (" me" if s["id"] == up["stage"] else "", escape(s["label"]), 100 * s["share"], round(100 * s["share"]))
        for s in flow["stages"]
    )
    fix = ""
    if up["fix"]:
        fix = '<h3>Fix this first: %s</h3><div class="file">%s</div><pre><code>%s</code></pre>' % tuple(
            escape(up["fix"][k]) for k in ("title", "file", "snippet")
        )
    return '<section class="compare"><h2>%s</h2><p class="verdict">%s</p><p class="sub">%s</p>%s%s<p class="kind">%s</p></section>' % (
        HEADING,
        escape(up["title"]),
        escape(_facts(flow)),
        rows,
        fix,
        LIMITS,
    )
