"""The report must not reassure: missing tests, untested setup and possible secrets are said out loud."""

import copy
import unittest

from aira.inlinetests import inline_test_lines
from aira.render_html import render_html
from aira.render_md import plain, render_md
from aira.report_model import build_model
from aira.risks import measured_risks, top_risks

from tests.test_regression_fixtures import area, measure


def risk_ids(d):
    return [r["evidence_check_id"] for r in d["scores"]["top_risks"]]


class NoTests(unittest.TestCase):
    def setUp(self):
        self.d = measure("f7-no-tests")

    def test_no_tests_is_the_first_risk_and_the_first_fix(self):
        self.assertEqual(risk_ids(self.d)[0], "tests.files")
        self.assertEqual(self.d["scores"]["fix_plan"][0]["check_id"], "tests.files")
        self.assertEqual(build_model(self.d)["first"][0]["check_id"], "tests.files")

    def test_a_test_command_with_no_tests_earns_nothing(self):
        self.assertEqual(area(self.d, "tests")["score"], 0)

    def test_grade_is_capped_and_the_report_says_why(self):
        s = measure("f10-no-tests-capped")["scores"]
        self.assertGreaterEqual(s["overall_score_out_of_100"], 55)
        self.assertEqual(s["grade"], "D")
        m = build_model(measure("f10-no-tests-capped"))
        for report in (render_md(m), render_html(m)):
            self.assertIn("Grade capped at D because there are no automated tests.", report)

    def test_a_repository_with_no_code_is_not_told_it_lacks_tests(self):
        d = copy.deepcopy(self.d)
        d["tests"]["source_code_files"] = 0
        self.assertNotIn("tests", [r["area_key"] for r in top_risks(d, d["scores"]["areas"], limit=99)])

    def test_agents_cannot_check_their_work_without_tests(self):
        self.assertEqual(self.d["scores"]["headline_questions"][0]["answer"], "partial")

    def test_mentioning_tests_in_ci_is_not_running_them(self):
        self.assertEqual(self.d["tests"]["ci_files_mentioning_tests"], [])

    def test_guard_proof_is_not_a_risk_when_there_is_no_guard(self):
        self.assertNotIn("proof.tests_of_checks", risk_ids(self.d))


class InlineTests(unittest.TestCase):
    def test_tests_inside_source_files_count_everywhere(self):
        d = measure("f9-inline-tests")
        self.assertEqual(d["tests"]["test_files"], 1)
        self.assertEqual(d["tests"]["files_with_inline_tests"], ["src/lib.rs"])
        self.assertEqual((d["tests"]["test_lines"], d["tests"]["source_lines"]), (14, 8))
        self.assertEqual(area(d, "tests")["score"], 3)
        self.assertIsNone(d["scores"]["grade_cap_reason"])
        self.assertEqual(d["scores"]["headline_questions"][0]["answer"], "yes")
        self.assertNotIn("tests", [r["area_key"] for r in d["scores"]["top_risks"]])

    def test_commented_out_or_quoted_tests_do_not_count(self):
        rust = "#[cfg(test)]\nmod tests {\n    #[test]\n    fn a() {}\n}\n"
        vitest = "if (import.meta.vitest) {\n  it('a', () => {});\n}\n"
        self.assertEqual(inline_test_lines("a.rs", "/*\n%s*/\n" % rust), 0)
        self.assertEqual(inline_test_lines("a.rs", 'const X: &str = r#"\n%s"#;\n' % rust), 0)
        self.assertEqual(inline_test_lines("a.rs", "fn f<'a>(x: &'a str) -> char { '\"' }\n" + rust), 5)
        self.assertEqual(inline_test_lines("a.ts", "/*\n%s*/\n" % vitest), 0)
        self.assertEqual(inline_test_lines("a.ts", "const x = `\n%s`;\n" % vitest), 0)
        self.assertEqual(inline_test_lines("a.ts", vitest), 3)

    def test_a_test_only_block_without_a_test_does_not_count(self):
        self.assertEqual(inline_test_lines("a.rs", "#[cfg(test)]\nmod helpers {\n    pub fn a() {}\n}\n"), 0)
        self.assertEqual(inline_test_lines("a.ts", "if (import.meta.vitest) {\n}\n"), 0)


class StartingTheApp(unittest.TestCase):
    def test_setup_files_never_answer_yes(self):
        q = measure("f7-no-tests")["scores"]["headline_questions"][1]
        self.assertEqual(q["answer"], "not tested")
        self.assertEqual(measure("f6-well-guarded")["scores"]["headline_questions"][1]["answer"], "not tested")

    def test_report_says_the_app_was_not_started(self):
        m = build_model(measure("f7-no-tests"))
        self.assertEqual(m["headlines"][1]["rag"], "amber")
        for report in (render_md(m), render_html(m)):
            self.assertIn("never starts the app", report)


class Secrets(unittest.TestCase):
    def setUp(self):
        self.d = measure("f8-secrets-hotspot")
        self.hits = {h["path"]: h for h in self.d["code_health"]["possible_committed_secrets"]}

    def test_hits_are_sorted_by_how_likely_they_are(self):
        self.assertEqual(self.hits["src/upload.ts"]["confidence"], "likely")
        self.assertEqual(self.hits[".env.local"]["confidence"], "likely")
        self.assertEqual(self.hits["docs/storage.md"]["confidence"], "review")
        self.assertEqual(self.hits["tests/upload.test.ts"]["confidence"], "review")
        self.assertNotIn(".env.local.example", self.hits)

    def test_public_or_placeholder_settings_and_samples_are_not_called_likely(self):
        for path in ("web/.env", "example/cert.p12", "certs/public.pem"):
            self.assertEqual(self.hits[path]["confidence"], "review", path)

    def test_a_test_settings_file_with_a_private_value_is_not_exempt(self):
        self.assertEqual(self.hits[".env.production.test"]["confidence"], "likely")

    def test_env_values_are_read_from_their_own_line(self):
        self.assertEqual(self.hits["empty/.env"]["confidence"], "review")
        self.assertEqual(self.hits["next/.env"]["confidence"], "likely")

    def test_short_password_names_and_urls_with_a_password_are_private(self):
        self.assertEqual(self.hits["short/.env"]["confidence"], "likely")
        self.assertEqual(self.hits["url/.env"]["confidence"], "likely")
        self.assertEqual(self.hits["local/.env"]["confidence"], "review")

    def test_secret_files_that_only_hold_templates_are_not_called_likely(self):
        for path in ("chart/templates/secret.yaml", "config/secrets.toml", "deploy/secrets.yaml", "config/secret.json"):
            self.assertEqual(self.hits[path]["confidence"], "review", path)
        for path in ("k8s/secret.yaml", "config/secrets.json", "compact/secrets.json"):
            self.assertEqual(self.hits[path]["confidence"], "likely", path)

    def test_browser_keys_and_documented_examples_are_not_called_likely(self):
        self.assertEqual(self.hits["web/maps.ts"]["confidence"], "review")
        self.assertEqual(self.hits["src/sample-key.ts"]["confidence"], "review")
        self.assertEqual(self.hits["src/maps.ts"]["confidence"], "likely")
        # A cloud key is never public by design, whatever the setting is called.
        self.assertEqual(self.hits["web/aws.ts"]["confidence"], "likely")

    def test_a_harmless_match_does_not_hide_a_real_one_on_the_same_line(self):
        for path in ("src/masked.ts", "src/mixed.ts"):
            self.assertEqual(self.hits[path]["confidence"], "likely", path)

    def test_a_hit_in_a_test_file_is_listed_with_its_location(self):
        d = copy.deepcopy(self.d)
        d["code_health"]["possible_committed_secrets"] = [self.hits["tests/upload.test.ts"]]
        m = build_model(d)
        for report in (render_md(m), render_html(m)):
            self.assertIn("tests/upload.test.ts:1", report)
            self.assertIn("in a test file", report)

    def test_a_file_name_cannot_add_markup_to_the_report(self):
        m = build_model(self.d)
        self.assertIn("docs/a'&lt;b&gt;\\[x\\](y).txt", render_md(m))
        self.assertNotIn("a`<b>", render_html(m))

    def test_escapes_in_a_file_name_cannot_undo_the_escaping(self):
        self.assertEqual(plain("a\\[x](y)|*"), "a\\\\\\[x\\](y)\\|\\*")
        self.assertEqual(plain("src/__init__.py"), "src/\\_\\_init\\_\\_.py")

    def test_a_key_in_source_is_the_top_risk(self):
        self.assertEqual(risk_ids(self.d)[0], "secrets.keys")

    def test_both_reports_list_paths_but_never_values(self):
        m = build_model(self.d)
        for report in (render_md(m), render_html(m)):
            self.assertIn("Possible committed secrets", report)
            self.assertIn("src/upload.ts", report)
            self.assertIn(".env.local", report)
            self.assertNotIn("QWERTYUIOP", report)

    def test_a_clean_scan_is_not_called_proof(self):
        self.assertIn("not proof", render_md(build_model(measure("f7-no-tests"))))


class SpecificRisks(unittest.TestCase):
    def test_a_measured_problem_names_the_file_and_beats_a_missing_tool(self):
        risks = {r["evidence_check_id"]: r for r in measure("f8-secrets-hotspot")["scores"]["top_risks"]}
        self.assertIn("src/billing.ts", risks["context.hotspot"]["evidence"])
        self.assertIn("7 of the last 7 commits", risks["context.hotspot"]["evidence"])
        self.assertNotIn("hygiene.tool", risks)


class LargeCommits(unittest.TestCase):
    def test_only_a_habit_of_large_commits_is_a_top_risk(self):
        for share, expected in ((0.06, False), (0.24, True)):
            d = copy.deepcopy(measure("f7-no-tests"))
            d["delivery"]["source_only"]["share_commits_over_500_lines"] = share
            next(a for a in d["scores"]["areas"] if a["key"] == "change_review")["failed_checks"] = [{"id": "review.large_commits", "gap": "g"}]
            ids = [r["evidence_check_id"] for r in measured_risks(d, d["scores"]["areas"])]
            self.assertEqual("review.large_commits" in ids, expected, share)


class CiClaims(unittest.TestCase):
    def test_test_scripts_and_wrapped_tools_count_as_running_tests(self):
        found = measure("f8-secrets-hotspot")["tests"]["ci_files_mentioning_tests"]
        self.assertEqual(found, [".github/workflows/%s.yml" % n for n in ("backend", "browser", "ci")])

    def test_clearing_a_build_cache_is_not_a_check_allowed_to_fail(self):
        ci = measure("f8-secrets-hotspot")["agent_constraints"]["ci_gates"]
        self.assertEqual(
            [e["location"] for e in ci["allowed_to_fail_gate_steps"]],
            [".github/workflows/%s.yml:8" % n for n in ("expression", "piggyback", "quoted", "substitution")],
        )


if __name__ == "__main__":
    unittest.main()
