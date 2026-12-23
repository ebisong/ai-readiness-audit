"""ai-readiness-audit helper: where pull request time goes, read from a file the user exported from GitHub.

This module never uses the network. The file comes from one read-only query (scripts/pr_timing.graphql) that is
run only with the user's permission; see docs/adr/0004. Nights and weekends count. Time spent as a draft doesn't.
"""

import json
import statistics
from datetime import datetime

MIN_PULL_REQUESTS = 10
SMALL_CHANGE_LINES = 200
MANY_FILES = 5
STAGES = ("review", "rework", "checks", "merge")
DEPENDENCY_BOTS = {"dependabot", "dependabot-preview", "renovate", "pre-commit-ci", "snyk-bot"}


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


def _open_clock(pr, opened, merged):
    """A function giving the hours a pull request had been open, not counting drafts, at a moment in time."""
    events = sorted((_hour(n.get("createdAt")), n.get("__typename")) for n in _nodes(pr, "drafts") if _hour(n.get("createdAt")) is not None)
    # A pull request whose first event is "ready" was opened as a draft.
    since = None if events and events[0][1] == "ReadyForReviewEvent" else opened
    stretches = []
    for when, kind in events:
        if kind == "ReadyForReviewEvent":
            since = when if since is None else since
        elif since is not None:
            stretches.append((since, when))
            since = None
    if since is not None:
        stretches.append((since, merged))
    return lambda when: sum(max(0.0, min(when, end) - start) for start, end in stretches)


def _is_author(pr, review):
    writer, reviewer = _get(pr, "author"), _get(review, "author")
    return any(_get(writer, k) is not None and _get(writer, k) == _get(reviewer, k) for k in ("id", "login"))


def _review_hours(pr, kind):
    """When accounts of one kind, other than the author, reviewed. An author's reply on GitHub is also a review."""
    found = [r for r in _nodes(pr, "reviews") if _get(r, "author", "__typename") == kind and not _is_author(pr, r)]
    return sorted(h for h in (_hour(r.get("submittedAt")) for r in found) if h is not None)


def _automatic(pr, pushed, clock):
    """Stretches after the last commit when a check was running or a review bot had not answered, without overlaps."""
    spans = []
    for c in _check_contexts(pr):
        start, end = _hour(c.get("startedAt")), _hour(c.get("completedAt"))
        if c.get("conclusion") != "SKIPPED" and start is not None and end is not None:
            spans.append((clock(start), clock(end)))
    spans += [(clock(pushed), clock(b)) for b in _review_hours(pr, "Bot") if b >= pushed][:1]
    joined, reached = [], clock(pushed)
    for start, end in sorted(spans):
        start = max(start, reached)
        if end > start:
            joined.append((start, end))
            reached = end
    return joined


def _stage_hours(total, commits, reviews, automatic):
    """Each stretch belongs to whatever ended it, except the hours when a check was running."""
    hours = dict.fromkeys(STAGES, 0.0)
    now = 0.0
    for when, stage in sorted([(c, "rework") for c in commits] + [(r, "review") for r in reviews]) + [(total, "merge")]:
        checking = sum(max(0.0, min(when, end) - max(now, begin)) for begin, end in automatic)
        hours["checks"] += checking
        hours[stage] += when - now - checking
        now = when
    return hours


def _partly_read(pr):
    """Whether GitHub held more events than the query asks for."""
    pages = [_get(pr, k, "pageInfo") for k in ("drafts", "commits", "reviews")]
    pages += [_get(n, "commit", "statusCheckRollup", "contexts", "pageInfo") for n in _nodes(pr, "final")]
    return any(_get(p, "hasPreviousPage") or _get(p, "hasNextPage") for p in pages)


def _split(pr):
    """One pull request's open time split into stages that add up to the whole, or None if it can't be used."""
    opened, merged = _hour(pr.get("createdAt")), _hour(pr.get("mergedAt"))
    if opened is None or merged is None or merged < opened or not _get(pr, "author", "__typename"):
        return None
    clock = _open_clock(pr, opened, merged)
    total = clock(merged)
    commits = [(_hour(_get(n, "commit", "committedDate")), _count(_get(n, "commit", "parents", "totalCount"))) for n in _nodes(pr, "commits")]
    commits = [(when, parents) for when, parents in commits if when is not None and when <= merged]
    # A commit with two parents brings in another branch, usually main. It starts the checks again but isn't rework.
    rework = [clock(when) for when, parents in commits if parents < 2 and clock(when) > 0]
    reviews = [clock(r) for r in _review_hours(pr, "User") if r <= merged and clock(r) > 0]
    pushed = max([when for when, _ in commits] + [opened])
    return {
        "number": _count(pr.get("number")),
        "opened": pr["createdAt"][:10],
        "total": total,
        "hours": _stage_hours(total, rework, reviews, _automatic(pr, pushed, clock)),
        "reviewed": bool(reviews),
        "untimed_checks": any(c.get("__typename") == "StatusContext" for c in _check_contexts(pr)),
        "partly_read": _partly_read(pr),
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
        "partly_read": sum(s["partly_read"] for s in split),
        "reviewed_by_a_person": sum(s["reviewed"] for s in split),
        "stages": [{"id": k, "hours": round(totals[k], 2), "share": round(totals[k] / whole, 3) if whole else 0.0} for k in STAGES],
        "small_change_lines": SMALL_CHANGE_LINES,
        "many_files": MANY_FILES,
        "small_changes": len(small),
        "small_changes_touching_many_files": sum(s["files"] >= MANY_FILES for s in small),
    }
