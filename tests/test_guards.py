"""Prove each repository guard passes on the real code and fails on a planted violation."""

import os
import shutil
import subprocess
import tempfile
import unittest

import arch_check
import run_checks
import size_budget
import verify_wiring

from tests import ROOT

PLANTED = os.path.join(ROOT, "tests", "fixtures", "planted-violations")


class ArchitectureGuard(unittest.TestCase):
    def test_real_package_passes(self):
        self.assertEqual(arch_check.check(arch_check.DEFAULT_PKG), [])

    def test_planted_package_fails_for_each_rule(self):
        problems = "\n".join(arch_check.check(os.path.join(PLANTED, "arch_pkg", "aira")))
        self.assertIn("network module 'socket'", problems)
        self.assertIn("'yaml' is not in the standard library", problems)
        self.assertIn("only common, knip_run may start processes", problems)
        self.assertIn("report layer must not import the measure layer", problems)
        self.assertIn("stray.py: module is not assigned to a layer", problems)


class SizeBudgetGuard(unittest.TestCase):
    def test_repository_has_no_file_over_the_hard_budget(self):
        self.assertEqual(size_budget.check(ROOT)[1], [])

    def test_oversized_file_fails_and_fixtures_are_skipped(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "tests", "fixtures"))
            for rel, n in (("big.py", 501), ("medium.py", 301), ("tests/fixtures/huge.py", 900)):
                with open(os.path.join(d, rel), "w") as fh:
                    fh.write("x = 1\n" * n)
            warnings, failures = size_budget.check(d, ["big.py", "medium.py", "tests/fixtures/huge.py"])
            self.assertEqual(failures, [("big.py", 501)])
            self.assertEqual(warnings, [("medium.py", 301)])
        finally:
            shutil.rmtree(d)


class WiringGuard(unittest.TestCase):
    def test_repository_wiring_passes(self):
        self.assertEqual(verify_wiring.verify(ROOT), [])

    def test_soft_fail_is_caught(self):
        problems = "\n".join(verify_wiring.verify(os.path.join(PLANTED, "wiring", "soft-fail")))
        self.assertIn("is allowed to fail", problems)
        self.assertIn("swallows failures with || true", problems)

    def test_missing_check_is_caught(self):
        problems = "\n".join(verify_wiring.verify(os.path.join(PLANTED, "wiring", "missing-check")))
        self.assertIn("does not run on pull_request", problems)
        self.assertIn("has no step that runs scripts/check.sh", problems)
        self.assertIn("pre-commit does not call", problems)
        self.assertIn("make check does not call", problems)


class ExpectedChecksGuard(unittest.TestCase):
    def ok(self, cid):
        return {"id": cid, "status": "pass", "output": ""}

    def test_all_expected_checks_passing_is_clean(self):
        self.assertEqual(run_checks.guard([self.ok(c) for c, _ in run_checks.EXPECTED]), [])

    def test_missing_skipped_and_failed_checks_fail_the_guard(self):
        ids = [c for c, _ in run_checks.EXPECTED]
        results = [self.ok(c) for c in ids[2:]]
        results[0]["status"] = "missing"
        results[1]["status"] = "fail"
        problems = "\n".join(run_checks.guard(results))
        self.assertIn("expected check '%s' did not run" % ids[0], problems)
        self.assertIn("was skipped (tool missing)", problems)
        self.assertIn("'%s' failed" % ids[3], problems)

    def test_ci_list_matches_expected(self):
        self.assertIn("unit-and-regression-tests", [c for c, _ in run_checks.EXPECTED])


class HygieneToolsCatchPlantedCode(unittest.TestCase):
    def tool(self, *args):
        return subprocess.run(list(args), cwd=os.path.join(PLANTED, "hygiene"), capture_output=True, text=True)

    def test_vulture_flags_dead_code(self):
        r = self.tool("vulture", "dead_code.py", "--min-confidence", "60")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("never_called_helper", r.stdout)

    def test_ruff_flags_unused_import(self):
        r = self.tool("ruff", "check", "--isolated", "--select", "F401", "unused_import.py")
        self.assertNotEqual(r.returncode, 0)

    def test_ruff_complexity_cap_from_project_config(self):
        d = tempfile.mkdtemp(dir=ROOT, prefix=".tmp-complexity-")
        try:
            body = "def too_complex(x):\n" + "".join("    if x == %d:\n        return %d\n" % (i, i) for i in range(31)) + "    return -1\n"
            with open(os.path.join(d, "too_complex.py"), "w") as fh:
                fh.write(body)
            r = subprocess.run(["ruff", "check", "--select", "C90", os.path.join(d, "too_complex.py")], cwd=ROOT, capture_output=True, text=True)
            self.assertIn("C901", r.stdout)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
