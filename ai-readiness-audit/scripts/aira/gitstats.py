"""ai-readiness-audit helper: gitstats."""

import re
import statistics
from collections import Counter

from .common import run_git


# ---------------------------------------------------------------- git history
def git_info(repo, max_commits):
    info = {"is_git_repo": False}
    if run_git(repo, ["rev-parse", "--is-inside-work-tree"]) is None:
        return info, []
    info["is_git_repo"] = True
    info["shallow"] = (run_git(repo, ["rev-parse", "--is-shallow-repository"]) or "").strip() == "true"
    info["branch"] = (run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]) or "").strip()
    total = run_git(repo, ["rev-list", "--count", "HEAD"])
    info["total_commits_on_branch"] = int(total.strip()) if total and total.strip().isdigit() else 0
    branches = run_git(repo, ["for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes"]) or ""
    bl = sorted(
        {
            re.sub(r"^refs/(heads|remotes/[^/]+)/", "", b.strip())
            for b in branches.splitlines()
            if b.strip() and not b.strip().endswith("/HEAD") and b.strip() not in ("refs/remotes/origin",)
        }
    )
    info["branches_visible"] = bl[:40]
    info["branch_count"] = len(bl)
    info["has_develop_branch"] = any(re.search(r"(^|/)(develop|dev|development)$", b) for b in bl)
    tags = run_git(repo, ["tag", "--list"]) or ""
    info["tag_count"] = len([t for t in tags.splitlines() if t.strip()])

    sep = "\x1e"
    log = (
        run_git(
            repo,
            [
                "log",
                "--no-merges",
                "-n",
                str(max_commits),
                "--date=short",
                "--format=" + sep + "%H%x1f%an%x1f%ad%x1f%s%x1f%b%x1f",
                "--numstat",
            ],
            timeout=120,
        )
        or ""
    )
    commits = []
    for chunk in log.split(sep):
        if not chunk.strip():
            continue
        lines = chunk.split("\n")
        parts = lines[0].split("\x1f")
        if len(parts) < 5:
            continue
        h, author, date, subject = parts[:4]
        body_lines, files = [], []
        file_stats = []
        added = deleted = 0
        for ln in lines[1:]:
            cols = ln.split("\t")
            if len(cols) == 3 and (cols[0].isdigit() or cols[0] == "-") and (cols[1].isdigit() or cols[1] == "-"):
                a, d, path = cols
                if " => " in path:  # rename: "old => new" or "dir/{old => new}"
                    path = re.sub(r"\{[^{}]* => ([^{}]*)\}", r"\1", path)
                    path = path.split(" => ")[-1]
                    path = path.replace("//", "/")
                files.append(path)
                ai_ = int(a) if a.isdigit() else 0
                di_ = int(d) if d.isdigit() else 0
                added += ai_
                deleted += di_
                file_stats.append((path, ai_, di_))
            else:
                body_lines.append(ln)
        body = "\n".join(body_lines)
        commits.append(
            {
                "hash": h[:10],
                "author": author,
                "date": date,
                "subject": subject,
                "body": body,
                "files": files,
                "added": added,
                "deleted": deleted,
                "file_stats": file_stats,
            }
        )
    merges = run_git(repo, ["log", "-n", str(max_commits), "--merges", "--format=%s"]) or ""
    info["merge_commits_in_window"] = len([m for m in merges.splitlines() if m.strip()])
    info["commits_analyzed"] = len(commits)
    if commits:
        info["newest_commit_date"] = commits[0]["date"]
        info["oldest_analyzed_commit_date"] = commits[-1]["date"]
        info["distinct_authors_in_window"] = len({c["author"] for c in commits})
    return info, commits


def churn_and_coupling(commits):
    churn = Counter()
    for c in commits:
        if len(c["files"]) > 100:  # bulk changes (formatting sweeps, vendor drops)
            continue
        for f in set(c["files"]):
            churn[f] += 1
    return churn


def recent_fix_commits(commits, hot_files):
    fix_re = re.compile(r"\b(fix(e[sd])?|bug|hotfix|revert|regression|broken)\b", re.I)
    fixes = Counter()
    total_fix = 0
    for c in commits:
        if fix_re.search(c["subject"]):
            total_fix += 1
            for f in set(c["files"]):
                if f in hot_files:
                    fixes[f] += 1
    return total_fix, fixes


def delivery_stats(commits, info):
    if not commits:
        return {"commits_analyzed": 0}
    sizes = [c["added"] + c["deleted"] for c in commits]
    files_per = [len(c["files"]) for c in commits]
    n = len(commits)
    pr_squash = sum(1 for c in commits if re.search(r"\(#\d+\)\s*$", c["subject"]))
    pr_merge = sum(1 for c in commits if re.search(r"^Merge pull request #\d+", c["subject"]))
    merges = info.get("merge_commits_in_window", 0)
    reviewed = sum(1 for c in commits if re.search(r"^(Reviewed-by|Acked-by):", c["body"], re.M))
    coauth = sum(1 for c in commits if re.search(r"^Co-authored-by:", c["body"], re.M))
    vague_re = re.compile(r"^(wip|fix|fixes|update|updates|changes|misc|stuff|\.+|test|asdf|minor|small fix|cleanup)\.?$", re.I)
    vague = sum(1 for c in commits if vague_re.match(c["subject"].strip()))
    conventional = sum(1 for c in commits if re.match(r"^(feat|fix|chore|docs|refactor|test|ci|build|perf|style)(\(.+\))?!?:", c["subject"]))
    return {
        "commits_analyzed": n,
        "median_lines_changed_per_commit": statistics.median(sizes),
        "p90_lines_changed_per_commit": sorted(sizes)[int(0.9 * (n - 1))],
        "share_commits_over_500_lines": round(sum(1 for s in sizes if s > 500) / n, 3),
        "share_commits_over_1000_lines": round(sum(1 for s in sizes if s > 1000) / n, 3),
        "median_files_per_commit": statistics.median(files_per),
        "squash_merge_pr_commits": pr_squash,
        "merge_pull_request_commits": merges if merges else pr_merge,
        "share_commits_linked_to_pr": round(min(1.0, (pr_squash + max(merges, pr_merge)) / n), 3),
        "commits_with_reviewed_by_trailer": reviewed,
        "commits_with_co_authored_by": coauth,
        "share_vague_commit_messages": round(vague / n, 3),
        "share_conventional_commit_messages": round(conventional / n, 3),
        "branches_visible": info.get("branches_visible", []),
        "has_develop_branch": info.get("has_develop_branch", False),
    }


def source_only_commit_stats(commits, generated):
    if not commits:
        return {"commits_analyzed": 0}
    sizes, raw_sizes = [], []
    files_per = []
    gen_lines = 0
    for c in commits:
        src = 0
        raw = 0
        nf = 0
        for path, a, d in c.get("file_stats", []):
            raw += a + d
            if path in generated:
                gen_lines += a + d
                continue
            src += a + d
            nf += 1
        sizes.append(src)
        raw_sizes.append(raw)
        files_per.append(nf)
    n = len(commits)
    return {
        "commits_analyzed": n,
        "median_lines_changed_per_commit": statistics.median(sizes),
        "p90_lines_changed_per_commit": sorted(sizes)[int(0.9 * (n - 1))],
        "share_commits_over_500_lines": round(sum(1 for s in sizes if s > 500) / n, 3),
        "share_commits_over_1000_lines": round(sum(1 for s in sizes if s > 1000) / n, 3),
        "median_files_per_commit": statistics.median(files_per),
        "generated_lines_changed_in_window": gen_lines,
        "raw_median_lines_changed_per_commit": statistics.median(raw_sizes),
    }
