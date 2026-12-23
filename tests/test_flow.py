"""Where pull request time goes: measured from an exported file, never from the network, and never scored."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from aira.main import collect
from aira.render_html import render_html
from aira.render_md import render_md
from aira.report_model import build_model

from tests import fixture_builder as fb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "ai-readiness-audit", "scripts")


def at(hours):
    """A GitHub timestamp this many hours after midnight on 1 March 2026."""
    minutes = round(hours * 60)
    return "2026-03-%02dT%02d:%02d:00Z" % (1 + minutes // 1440, minutes // 60 % 24, minutes % 60)


def pull(merged, commits=(0,), reviews=(), checks=(), ready=None, drafts=(), updates=(), lines=50, files=2, author=None, number=1, partial=False):
    """One pull request opened at hour 0. reviews: (hour, "User" or "Bot", who). checks: (start, end).

    ready: opened as a draft, ready at that hour. drafts: (back to draft, ready again). updates: merges from main.
    """
    events = [("ReadyForReviewEvent", ready)] if ready is not None else []
    events += [e for back, again in drafts for e in (("ConvertToDraftEvent", back), ("ReadyForReviewEvent", again))]
    pushed = sorted([(c, 1) for c in commits] + [(u, 2) for u in updates])
    return {
        "number": number,
        "createdAt": at(0),
        "mergedAt": at(merged),
        "additions": lines,
        "deletions": 0,
        "changedFiles": files,
        "author": author or {"__typename": "User", "id": "writer"},
        "drafts": {"nodes": [{"__typename": kind, "createdAt": at(h)} for kind, h in events]},
        "commits": {
            "pageInfo": {"hasPreviousPage": partial},
            "nodes": [{"commit": {"committedDate": at(c), "parents": {"totalCount": n}}} for c, n in pushed],
        },
        "reviews": {"nodes": [{"submittedAt": at(r[0]), "author": {"__typename": r[1], "id" if r[1] == "User" else "login": r[-1]}} for r in reviews]},
        "final": {
            "nodes": [
                {
                    "commit": {
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [{"__typename": "CheckRun", "startedAt": at(s), "completedAt": at(e), "conclusion": "SUCCESS"} for s, e in checks]
                            }
                        }
                    }
                }
            ]
        },
    }


def export(pulls):
    return {"data": {"repository": {"pullRequests": {"nodes": pulls}}}}


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.repo = os.path.join(cls.tmp, "repo")
        fb.build("f5-hygiene", cls.repo)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def audit(self, content):
        path = os.path.join(self.tmp, "prs.json")
        with open(path, "w") as fh:
            fh.write(content if isinstance(content, str) else json.dumps(content))
        return collect(self.repo, 500, pr_history=path)

    def flow(self, pulls):
        return self.audit(export(pulls))["flow"]

    def hours(self, one):
        """Hours per stage for ten copies of one pull request, so the slowest-tenth rule drops exactly one."""
        flow = self.flow([dict(one, number=n) for n in range(10)])
        return {s["id"]: round(s["hours"] / 9, 2) for s in flow["stages"]}

    # ---- splitting the time
    def test_each_hour_lands_in_one_stage(self):
        got = self.hours(pull(20, commits=(0, 8), reviews=[(5, "User", "reviewer"), (15, "User", "reviewer")], checks=[(8, 10)]))
        self.assertEqual(got, {"review": 10.0, "rework": 3.0, "checks": 2.0, "merge": 5.0})

    def test_draft_time_is_not_counted(self):
        self.assertEqual(self.hours(pull(10, ready=6, reviews=[(9, "User", "reviewer")]))["review"], 3.0)

    def test_only_the_draft_stretch_is_left_out_when_a_pull_request_goes_back_to_draft(self):
        got = self.hours(pull(130, drafts=[(120, 129)], reviews=[(110, "User", "reviewer")]))
        self.assertEqual(got, {"review": 110.0, "rework": 0.0, "checks": 0.0, "merge": 11.0})

    def test_updating_the_branch_from_main_is_not_rework(self):
        got = self.hours(pull(49, reviews=[(2, "User", "reviewer")], updates=[48], checks=[(48, 48.5)]))
        self.assertEqual(got, {"review": 2.0, "rework": 0.0, "checks": 0.5, "merge": 46.5})

    def test_a_coding_agents_own_reply_is_not_a_review_bot(self):
        agent = {"__typename": "Bot", "login": "copilot-swe-agent"}
        got = self.hours(pull(31, author=agent, reviews=[(30, "User", "reviewer"), (30.5, "Bot", "copilot-swe-agent")]))
        self.assertEqual((got["review"], got["checks"]), (30.0, 0.0))

    def test_the_authors_own_replies_are_not_a_review(self):
        got = self.hours(pull(10, reviews=[(4, "User", "writer")]))
        self.assertEqual((got["review"], got["merge"]), (0.0, 10.0))

    def test_a_review_bot_counts_as_an_automatic_check(self):
        got = self.hours(pull(10, reviews=[(2, "Bot")]))
        self.assertEqual((got["review"], got["checks"], got["merge"]), (0.0, 2.0, 8.0))

    def test_a_check_that_ends_after_the_merge_is_cut_at_the_merge(self):
        self.assertEqual(self.hours(pull(3, checks=[(0, 9)]))["checks"], 3.0)

    def test_a_bot_that_answered_in_draft_is_not_waited_for_again(self):
        got = self.hours(pull(100, ready=10, reviews=[(2, "Bot"), (90, "Bot")]))
        self.assertEqual((got["checks"], got["merge"]), (0.0, 90.0))

    def test_a_check_rerun_days_later_does_not_count_the_days_between(self):
        got = self.hours(pull(100, reviews=[(95, "User", "reviewer")], checks=[(0, 1), (90, 91)]))
        self.assertEqual(got, {"review": 93.0, "rework": 0.0, "checks": 2.0, "merge": 5.0})

    def test_checks_running_side_by_side_count_once(self):
        self.assertEqual(self.hours(pull(10, checks=[(0, 3), (1, 2), (2, 4)]))["checks"], 4.0)

    def test_shares_add_up_to_100(self):
        flow = self.flow([pull(20 + n, commits=(0, 7), reviews=[(5, "User", "r")], checks=[(7, 8)], number=n) for n in range(12)])
        self.assertAlmostEqual(sum(s["share"] for s in flow["stages"]), 1.0, places=2)

    # ---- which pull requests count
    def test_the_slowest_tenth_does_not_decide_the_result(self):
        usual = [pull(4, reviews=[(4, "User", "r")], number=n) for n in range(19)]
        flow = self.flow(usual + [pull(600, commits=(0, 600), number=99)])
        self.assertEqual(flow["hold_up"]["id"], "review")
        self.assertEqual(flow["slowest_left_out"], 2)

    def test_dependency_bots_are_left_out_but_coding_agents_count(self):
        bot = {"__typename": "Bot", "login": "dependabot"}
        agent = {"__typename": "Bot", "login": "copilot-swe-agent"}
        pulls = [pull(5, author=bot, number=n) for n in range(3)] + [pull(5, author=agent, number=n) for n in range(10, 20)]
        flow = self.flow(pulls)
        self.assertEqual((flow["pull_requests"], flow["dependency_updates_left_out"]), (10, 3))

    def test_pull_requests_opened_by_a_workflow_count(self):
        workflow = {"__typename": "Bot", "login": "github-actions"}
        self.assertEqual(self.flow([pull(5, author=workflow, number=n) for n in range(10)])["pull_requests"], 10)

    def test_partly_read_pull_requests_are_said_out_loud(self):
        data = self.audit(export([pull(5, number=n, partial=n < 2) for n in range(10)]))
        self.assertEqual(data["flow"]["partly_read"], 2)
        self.assertIn("2 pull requests had more activity than the audit reads", render_md(build_model(data)))

    # ---- naming the hold-up
    def test_each_hold_up_gets_its_own_fix(self):
        cases = {
            "review": dict(merged=10, reviews=[(9, "User", "r")]),
            "checks": dict(merged=10, checks=[(0, 9)]),
            "merge": dict(merged=10),
            "rework": dict(merged=10, commits=(0, 9)),
            "spread": dict(merged=10, commits=(0, 9), files=9),
        }
        titles = set()
        for want, kw in cases.items():
            with self.subTest(want):
                flow = self.flow([pull(number=n, **kw) for n in range(10)])
                self.assertEqual(flow["hold_up"]["id"], want)
                titles.add(flow["hold_up"]["fix"]["title"])
        self.assertEqual(len(titles), 5)

    def test_big_changes_touching_many_files_are_not_called_spread(self):
        flow = self.flow([pull(10, commits=(0, 9), files=9, lines=900, number=n) for n in range(10)])
        self.assertEqual(flow["hold_up"]["id"], "rework")

    def test_fast_pull_requests_are_not_blamed(self):
        flow = self.flow([pull(0.5, number=n) for n in range(10)])
        self.assertEqual(flow["hold_up"]["id"], "none")
        self.assertIsNone(flow["hold_up"]["fix"])

    def test_exactly_half_within_an_hour_is_enough(self):
        flow = self.flow([pull(0.5 if n < 5 else 2, number=n) for n in range(10)])
        self.assertEqual(flow["hold_up"]["id"], "none")

    def test_checks_without_times_are_said_out_loud(self):
        one = pull(10)
        one["final"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"] = [{"__typename": "StatusContext"}]
        data = self.audit(export([dict(one, number=n) for n in range(10)]))
        self.assertEqual(data["flow"]["with_untimed_checks"], 10)
        self.assertIn("10 pull requests had checks that report no times", render_md(build_model(data)))

    def test_pull_requests_with_a_deleted_author_are_skipped(self):
        gone = [dict(pull(5, number=n), author=None) for n in range(3)]
        self.assertEqual(self.flow(gone + [pull(5, number=n) for n in range(10, 20)])["pull_requests"], 10)

    def test_every_measured_small_change_is_counted(self):
        self.assertEqual(self.flow([pull(5, number=n) for n in range(10)])["small_changes"], 10)

    # ---- not measured
    def test_without_a_usable_file_it_says_not_measured(self):
        bad = {
            "nine pull requests": export([pull(5, number=n) for n in range(9)]),
            "not JSON": "<html>502 Bad Gateway</html>",
            "no access": {"data": {"repository": None}, "errors": [{"message": "x"}]},
            "wrong shape": [1, 2],
            "empty object": {},
            "nested too deep": "[" * 200000,
            "login is a list": export([pull(5, author={"__typename": "Bot", "login": []})]),
            "broken rows": export([None, {"number": 1}, {"createdAt": "yesterday", "mergedAt": 4}]),
        }
        for name, content in bad.items():
            with self.subTest(name):
                data = self.audit(content)
                self.assertEqual(data["flow"]["status"], "not measured")
                self.assertTrue(data["flow"]["reason"])
                self.assertIn("scores", data)

    def test_a_missing_file_or_no_file_is_not_measured(self):
        for path in (None, os.path.join(self.tmp, "nope.json")):
            self.assertEqual(collect(self.repo, 500, pr_history=path)["flow"]["status"], "not measured")

    # ---- reports
    def test_scores_do_not_change(self):
        with_file = self.audit(export([pull(10, number=n) for n in range(10)]))
        self.assertEqual(with_file["scores"], collect(self.repo, 500)["scores"])

    def test_both_reports_show_the_hold_up_and_the_fix(self):
        data = self.audit(export([pull(10, reviews=[(9, "User", "r")], number=n) for n in range(10)]))
        model = build_model(data)
        for text in (render_html(model), render_md(model)):
            self.assertIn("What is slowing you down", text)
            self.assertIn(data["flow"]["hold_up"]["fix"]["title"], text)
            self.assertIn("90%", text)
        self.assertNotRegex(render_md(model), r"[^\n`]```")

    def test_reports_say_not_measured_and_old_stats_files_still_render(self):
        data = collect(self.repo, 500)
        for text in (render_html(build_model(data)), render_md(build_model(data))):
            self.assertIn("Where pull request time goes", text)
        del data["flow"]
        for text in (render_html(build_model(data)), render_md(build_model(data))):
            self.assertNotIn("What is slowing you down", text)

    # ---- the export
    def test_the_command_line_takes_the_file(self):
        prs, out = os.path.join(self.tmp, "cli.json"), os.path.join(self.tmp, "out.json")
        with open(prs, "w") as fh:
            json.dump(export([pull(10, number=n) for n in range(10)]), fh)
        subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "collect_stats.py"), self.repo, "--pr-history", prs, "--out", out], check=True, capture_output=True
        )
        with open(out) as fh:
            self.assertEqual(json.load(fh)["flow"]["status"], "measured")

    def test_the_query_asks_only_for_approved_fields(self):
        """An allowlist: a new field needs a decision (docs/adr/0004), not only a word nobody thought to ban."""
        approved = """
            query owner repo count String Int repository name pullRequests states MERGED first last orderBy field UPDATED_AT
            direction DESC nodes number createdAt mergedAt additions deletions changedFiles author __typename on User id Bot
            drafts timelineItems itemTypes READY_FOR_REVIEW_EVENT CONVERT_TO_DRAFT_EVENT ReadyForReviewEvent ConvertToDraftEvent
            commits commit committedDate parents totalCount pageInfo hasPreviousPage hasNextPage reviews submittedAt final
            statusCheckRollup contexts CheckRun startedAt completedAt conclusion
        """
        with open(os.path.join(SCRIPTS, "pr_timing.graphql")) as fh:
            query = re.sub(r"#.*", "", fh.read())
        # Only an app's login may be read, never a person's.
        query = re.sub(r"\.\.\. on Bot \{ login \}", "", query)
        self.assertEqual(set(re.findall(r"[A-Za-z_]+", query)) - set(approved.split()), set())
        with open(os.path.join(os.path.dirname(SCRIPTS), "SKILL.md")) as fh:
            self.assertIn("pr_timing.graphql", fh.read())


if __name__ == "__main__":
    unittest.main()
