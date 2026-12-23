"""Regression fixtures: each JSON fixture is built into a real git repo and its measured results are pinned."""

import json
import os
import shutil
import tempfile
import unittest

from aira.main import collect

from tests import ROOT
from tests import fixture_builder as fb

_CACHE = {}


def measure(name):
    if name not in _CACHE:
        d = tempfile.mkdtemp(prefix="air-%s-" % name)
        try:
            fb.build(name, d)
            _CACHE[name] = (collect(d, 500), collect(d, 500))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return _CACHE[name][0]


def area(data, key):
    return next(a for a in data["scores"]["areas"] if a["key"] == key)


class RegressionFixtures(unittest.TestCase):
    def test_every_fixture_is_deterministic(self):
        for name in fb.fixture_names():
            measure(name)
            a, b = (dict(x) for x in _CACHE[name])
            a.pop("generated_at_utc"), b.pop("generated_at_utc")
            a.pop("repo_path"), b.pop("repo_path")
            self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True), name)

    def test_f1_custom_architecture_check_traced_through_npm_script(self):
        d = measure("f1-custom-arch")
        tc = d["method"]["enforcement"]["traced_checks"]
        pr = tc["in_pr_ci"]
        self.assertEqual([(r["ci_file"], r["job"], r["step"], r["line"]) for r in pr], [(".github/workflows/ci.yml", "lint", "Lint", 11)])
        self.assertIn("tools/eslint-ports.mjs", [c["source"] for c in pr[0]["check_sources"]])
        sched = tc["schedule_only"]
        self.assertEqual([(r["ci_file"], r["job"]) for r in sched], [(".github/workflows/test-map.yml", "hubs")])
        self.assertIn("tools/arch.mjs", [c["source"] for c in sched[0]["check_sources"]])
        self.assertEqual(area(d, "architecture_enforcement")["score"], 3)

    def test_f2_generated_files_excluded_from_commit_size(self):
        d = measure("f2-generated")
        so = d["delivery"]["source_only"]
        self.assertGreater(d["delivery"]["median_lines_changed_per_commit"], 1000)
        self.assertLessEqual(so["median_lines_changed_per_commit"], 10)
        excluded = json.dumps(d["generated_files"])
        self.assertIn("plugins/kit/scripts/bundle.js", excluded)
        self.assertIn("src/vendorish.min.js", excluded)
        self.assertEqual(area(d, "change_review")["score"], 3)

    def test_f3_reporting_steps_are_informational(self):
        d = measure("f3-reporting")
        ci = d["agent_constraints"]["ci_gates"]
        self.assertEqual([e["location"] for e in ci["allowed_to_fail_gate_steps"]], [".github/workflows/mutation-pr.yml:16"])
        info = [e["location"] for e in ci["allowed_to_fail_informational_steps"]]
        for loc in (".github/workflows/doors-issues.yml:9", ".github/workflows/doors-issues.yml:12", ".github/workflows/mutation-pr.yml:8"):
            self.assertIn(loc, info)
        self.assertTrue(any(i.startswith(".github/workflows/ci-report.yml") for i in info))
        self.assertEqual(area(d, "gates")["score"], 2)

    def test_f4_agent_hooks_found_in_plugin_and_cursor_folders(self):
        d = measure("f4-agent-hooks")
        found = {h["file"]: h["events"] for h in d["evolvability_fitness_functions"]["agent_hooks"]["agent_hooks_found"]}
        self.assertEqual(found[".cursor/hooks.json"], ["afterFileEdit"])
        self.assertEqual(found["plugins/kit/hooks/hooks.json"], ["PreToolUse", "Stop"])
        self.assertIn("User-level hooks", d["evolvability_fitness_functions"]["agent_hooks"]["note"])
        self.assertEqual(area(d, "gates")["score"], 1)

    def test_f5_hygiene_guards_count_only_when_they_fail_the_build(self):
        d = measure("f5-hygiene")
        hy = d["agent_constraints"]["code_hygiene"]
        self.assertEqual(hy["categories_gated"], ["complexity", "dead_code", "unused_dependencies"])
        self.assertEqual([c["tools"] for c in hy["in_ci_but_allowed_to_fail"]], [["jscpd"]])
        self.assertEqual(hy["linter_hygiene_rules"]["eslint"]["categories"], ["complexity"])
        self.assertEqual([h["hook_file"] for h in hy["in_hooks"]], [".husky/pre-push"])
        self.assertEqual(hy["knip_run"]["status"], "not measured")
        self.assertEqual(area(d, "code_hygiene_guards")["score"], 3)

    def test_f6_well_guarded_matches_published_benchmark(self):
        d = measure("f6-well-guarded")
        with open(os.path.join(ROOT, "ai-readiness-audit", "benchmarks.json")) as fh:
            bench = {b["name"]: b for b in json.load(fh)["benchmarks"]}
        b = bench["Well-guarded fixture"]
        self.assertEqual(d["scores"]["overall_score_out_of_100"], b["score"])
        self.assertEqual(d["helper_version"], b["helper_version"])
        self.assertEqual(d["scores"]["fix_plan"], [])

    def test_f7_to_f10_scores_and_grades(self):
        capped = "Grade capped at D because there are no automated tests."
        for name, expected in {
            "f7-no-tests": (44, "D", None),
            "f8-secrets-hotspot": (33, "F", None),
            "f9-inline-tests": (44, "D", None),
            "f10-no-tests-capped": (83, "D", capped),
        }.items():
            s = measure(name)["scores"]
            self.assertEqual((s["overall_score_out_of_100"], s["grade"], s["grade_cap_reason"]), expected, name)

    def test_f7_and_f9_differ_only_where_tests_exist(self):
        self.assertEqual(area(measure("f7-no-tests"), "tests")["score"], 0)
        self.assertEqual(area(measure("f9-inline-tests"), "tests")["score"], 3)


if __name__ == "__main__":
    unittest.main()
