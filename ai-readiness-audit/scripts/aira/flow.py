"""ai-readiness-audit helper: where pull request time goes, read from a file the user exported from GitHub.

This module never uses the network. The file comes from one read-only query (scripts/pr_timing.graphql) that is
run only with the user's permission; see docs/adr/0004. All hours are clock hours, nights and weekends included.
"""

import json
import statistics
from datetime import datetime

MIN_PULL_REQUESTS = 10
SMALL_CHANGE_LINES = 200
MANY_FILES = 5
STAGES = ("review", "rework", "checks", "merge")
DEPENDENCY_BOTS = {"dependabot", "dependabot-preview", "renovate", "github-actions", "pre-commit-ci", "snyk-bot"}


def not_measured(reason):
    return {"status": "not measured", "reason": reason}


def _get(value, *keys):
    """Follow keys through nested objects; None as soon as one is missing."""
    for k in keys:
        value = value.get(k) if isinstance(value, dict) else None
    return value


def _nodes(value, *keys):
    found = _get(value, *(keys + ("nodes",)))
    return [n for n in found if isinstance(n, dict)] if isinstance(found, list) else []


def _hour(text):
    """A GitHub timestamp as hours since 1970, or None."""
    try:
        return (datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ") - datetime(1970, 1, 1)).total_seconds() / 3600
    except (TypeError, ValueError):
        return None


def _count(value):
    return value if isinstance(value, int) else 0


def _check_contexts(pr):
    return [c for commit in _nodes(pr, "final") for c in _nodes(commit, "commit", "statusCheckRollup", "contexts")]


def _automatic(pr, pushed, waiting_from, merged):
    """Stretches after the last commit when a check was running or a review bot had not answered, without overlaps.

    pushed is when the last commit was made; waiting_from is that or the moment the draft became ready, if later.
    """
    spans = []
    for c in _check_contexts(pr):
        start, end = _hour(c.get("startedAt")), _hour(c.get("completedAt"))
        if c.get("conclusion") != "SKIPPED" and start is not None and end is not None:
            spans.append((start, end))
    bots = [_hour(r.get("submittedAt")) for r in _nodes(pr, "reviews") if _get(r, "author", "__typename") == "Bot"]
    answered = sorted(b for b in bots if b is not None and b >= pushed)[:1]
    spans += [(waiting_from, b) for b in answered]
    joined, reached = [], waiting_from
    for start, end in sorted(spans):
        start, end = max(start, reached), min(end, merged)
        if end > start:
            joined.append((start, end))
            reached = end
    return joined


def _reviews_by_others(pr):
    """Hours of each review by a person who isn't the author. An author's reply on GitHub is also a review."""
    writer = _get(pr, "author", "id")
    reviews = [r for r in _nodes(pr, "reviews") if _get(r, "author", "__typename") == "User"]
    return [_hour(r.get("submittedAt")) for r in reviews if writer is None or _get(r, "author", "id") != writer]


def _stage_hours(start, merged, commits, reviews, automatic):
    """Each stretch belongs to whatever ended it, except the hours when a check was running."""
    hours = dict.fromkeys(STAGES, 0.0)
    now = start
    for when, stage in sorted([(c, "rework") for c in commits] + [(r, "review") for r in reviews]) + [(merged, "merge")]:
        checking = sum(max(0.0, min(when, end) - max(now, begin)) for begin, end in automatic)
        hours["checks"] += checking
        hours[stage] += when - now - checking
        now = when
    return hours


def _split(pr):
    """One pull request's open time split into stages that add up to the whole, or None if it can't be used."""
    opened, merged = _hour(pr.get("createdAt")), _hour(pr.get("mergedAt"))
    if opened is None or merged is None or not _get(pr, "author", "__typename"):
        return None
    ready = [h for h in (_hour(n.get("createdAt")) for n in _nodes(pr, "ready")) if h is not None and h <= merged]
    start = max([opened] + ready)
    if merged < start:
        return None
    pushes = [_hour(_get(n, "commit", "committedDate")) for n in _nodes(pr, "commits")]
    pushes = [c for c in pushes if c is not None and c <= merged]
    commits = [c for c in pushes if c > start]
    reviews = [r for r in _reviews_by_others(pr) if r is not None and start < r <= merged]
    pushed = max(pushes or [start])
    return {
        "number": _count(pr.get("number")),
        "opened": pr["createdAt"][:10],
        "total": merged - start,
        "hours": _stage_hours(start, merged, commits, reviews, _automatic(pr, pushed, max(start, pushed), merged)),
        "reviewed": bool(reviews),
        "untimed_checks": any(c.get("__typename") == "StatusContext" for c in _check_contexts(pr)),
        "lines": _count(pr.get("additions")) + _count(pr.get("deletions")),
        "files": _count(pr.get("changedFiles")),
    }


def _is_dependency_bot(pr):
    login = _get(pr, "author", "login")
    return isinstance(login, str) and login in DEPENDENCY_BOTS


def measure_flow(path):
    if not path:
        return not_measured("no pull request history was given")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return not_measured("the pull request history file could not be read")
    pulls = _nodes(data, "data", "repository", "pullRequests")
    kept = [p for p in pulls if not _is_dependency_bot(p)]
    split = [s for s in map(_split, kept) if s]
    if len(split) < MIN_PULL_REQUESTS:
        return not_measured("%d usable merged pull requests were found, and at least %d are needed" % (len(split), MIN_PULL_REQUESTS))

    # A few pull requests that sat for weeks would decide the result on their own, so the slowest tenth is left out.
    left_out = len(split) // 10
    used = sorted(split, key=lambda s: (s["total"], s["number"]))[: len(split) - left_out]
    totals = {k: sum(s["hours"][k] for s in used) for k in STAGES}
    whole = sum(totals.values())
    small = [s for s in split if s["lines"] <= SMALL_CHANGE_LINES]
    return {
        "status": "measured",
        "pull_requests": len(split),
        "dependency_updates_left_out": len(pulls) - len(kept),
        "slowest_left_out": left_out,
        "first_opened": min(s["opened"] for s in split),
        "last_opened": max(s["opened"] for s in split),
        "median_hours_to_merge": round(statistics.median(s["total"] for s in split), 2),
        "merged_within_an_hour": sum(s["total"] <= 1 for s in split),
        "with_untimed_checks": sum(s["untimed_checks"] for s in split),
        "reviewed_by_a_person": sum(s["reviewed"] for s in split),
        "stages": [{"id": k, "hours": round(totals[k], 2), "share": round(totals[k] / whole, 3) if whole else 0.0} for k in STAGES],
        "small_change_lines": SMALL_CHANGE_LINES,
        "many_files": MANY_FILES,
        "small_changes": len(small),
        "small_changes_touching_many_files": sum(s["files"] >= MANY_FILES for s in small),
    }
