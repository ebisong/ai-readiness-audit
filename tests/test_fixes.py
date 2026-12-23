"""The fix library covers every scored check and the plan is deterministic."""

import unittest

from aira.checks import CHECK_IDS, build_area
from aira.fixes import FIXES, RISKS, fix_plan, pick
from aira.risks import missing_guard_risks

FINAL_AREAS = [
    "agent_harness",
    "boundary_policy",
    "architecture_enforcement",
    "guard_proof",
    "tests",
    "static_checks",
    "code_hygiene_guards",
    "gates",
    "environment",
    "context_size",
    "specs_decisions",
    "change_review",
]


class FixLibrary(unittest.TestCase):
    def test_every_scored_check_has_a_fix_with_a_snippet(self):
        for key in FINAL_AREAS:
            for cid in CHECK_IDS[key]:
                self.assertIn(cid, FIXES, cid)
                for eco in ("js", "python", "go", "other"):
                    v = pick(FIXES[cid], eco)
                    self.assertTrue(v["file"] and v["language"] and v["snippet"].strip(), (cid, eco))

    def test_every_area_has_plain_risk_text(self):
        for key in FINAL_AREAS:
            self.assertEqual(len(RISKS[key]), 3)

    def test_build_area_rejects_misaligned_ids(self):
        with self.assertRaises(ValueError):
            build_area("guard_proof", "x", [(1, True, "a")], [(True, "g")])

    def test_top_risks_order_and_fix_plan(self):
        a = build_area("gates", "Gates", [(1, False, "e")] * 4, [(False, "g%d" % i) for i in range(4)], kind="enforcement")
        b = build_area(
            "context_size", "Context", [(1, True, "e")] * 2 + [(1, False, "e")] * 2, [(True, "x")] * 2 + [(False, "long"), (False, "deep")], kind="context"
        )
        risks = missing_guard_risks([b, a])
        self.assertEqual([r["area_key"] for r in risks], ["gates", "context_size"])
        gaps = [{"area": "Gates", "area_key": "gates", "kind": "enforcement", "check_id": "gates.ci", "gap": "g0"}] * 2
        plan = fix_plan(gaps, {"agent_constraints": {"languages_detected": ["python"]}})
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["ecosystem"], "python")
        self.assertIn("pytest", plan[0]["snippet"])
        self.assertEqual(plan, fix_plan(gaps, {"agent_constraints": {"languages_detected": ["python"]}}))


if __name__ == "__main__":
    unittest.main()
