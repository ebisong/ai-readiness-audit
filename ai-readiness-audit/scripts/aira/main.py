"""ai-readiness-audit helper: command line entry point."""

import argparse
import json

from .common import VERSION
from .flow import measure_flow
from .hold_up import name_hold_up
from .raw import _collect_raw
from .score_base import score_constraints
from .score_method import score_method

DESCRIPTION = "Gather read-only git and file stats for the AI-readiness audit and score them. Writes JSON."


def collect(repo, max_commits, knip=False, pr_history=None):
    data = _collect_raw(repo, max_commits, knip)
    data["scores"] = score_method(data, score_constraints(data, data["agent_constraints"]))
    data["flow"] = name_hold_up(measure_flow(pr_history))
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=DESCRIPTION)
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--out", help="write JSON to this file instead of stdout (use a path outside the repo, e.g. /tmp)")
    ap.add_argument("--max-commits", type=int, default=500)
    ap.add_argument(
        "--run-knip",
        action="store_true",
        help="opt-in: run a locally installed knip (npx --no-install) read-only and report counts; ask the user first",
    )
    ap.add_argument("--pr-history", help="opt-in: a file exported with scripts/pr_timing.graphql; adds where pull request time goes")
    a = ap.parse_args(argv)
    try:
        data = collect(a.repo, a.max_commits, a.run_knip, a.pr_history)
    except Exception as e:  # never crash the audit; report the failure
        data = {"helper_version": VERSION, "error": "%s: %s" % (type(e).__name__, e)}
    text = json.dumps(data, indent=2)
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
        print("wrote " + a.out)
    else:
        print(text)
    return 0
