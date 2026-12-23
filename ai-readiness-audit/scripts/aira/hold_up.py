"""ai-readiness-audit helper: name the biggest hold-up in pull request time and the one fix to make first.

Reads only the measured numbers from flow.py. It never changes a score: see docs/adr/0004.
"""

from .fix_library_flow import HOLD_UPS

SPREAD_SHARE = 1 / 3

LABELS = {
    "review": "Waiting for a person to review",
    "rework": "Changing the code after the pull request opened",
    "checks": "Waiting for automatic checks",
    "merge": "Finished, waiting for someone to merge",
}


def name_hold_up(flow):
    """The measured flow with a plain label on each stage, plus the hold-up and its fix."""
    if flow["status"] != "measured":
        return flow
    stage = max(flow["stages"], key=lambda s: s["share"])["id"]
    hold_up = stage
    small, spread = flow["small_changes"], flow["small_changes_touching_many_files"]
    if 2 * flow["merged_within_an_hour"] >= flow["pull_requests"]:
        stage, hold_up = None, "none"
    elif stage == "rework" and small and spread / small >= SPREAD_SHARE:
        hold_up = "spread"
    title, fix = HOLD_UPS[hold_up]
    return dict(
        flow,
        stages=[dict(s, label=LABELS[s["id"]]) for s in flow["stages"]],
        hold_up={"id": hold_up, "stage": stage, "title": title, "fix": fix},
    )
