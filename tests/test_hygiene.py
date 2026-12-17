"""Unit tests for code hygiene guard detection."""

import unittest

from aira import hygiene


class HygieneDetection(unittest.TestCase):
    def test_command_tools_and_categories(self):
        hits = hygiene._tools_in("npx knip && vulture src && npx jscpd src", {})
        self.assertEqual(sorted(hits), ["jscpd", "knip", "vulture"])
        self.assertEqual(hits["knip"], {"dead_code", "unused_dependencies"})

    def test_linter_rules_count_only_with_a_matching_command(self):
        linters = {"eslint": ({"complexity"}, {"eslint.config.mjs"})}
        self.assertIn("eslint (hygiene rules)", hygiene._tools_in("npx eslint .", linters))
        self.assertNotIn("eslint (hygiene rules)", hygiene._tools_in("npx prettier --check .", linters))

    def test_warn_level_rules_do_not_count(self):
        import re

        rx = dict(hygiene.ESLINT_RULES)["complexity"]
        self.assertTrue(re.search(rx, 'complexity: ["error", 10]'))
        self.assertTrue(re.search(rx, '"max-lines": [2, 300]'))
        self.assertFalse(re.search(rx, '"max-depth": ["warn", 3]'))

    def test_ruff_complexity_selection(self):
        self.assertTrue(hygiene.RUFF_COMPLEXITY_RE.search('select = ["E", "F", "C90"]'))
        self.assertFalse(hygiene.RUFF_COMPLEXITY_RE.search('select = ["E", "F"]'))

    def test_expand_follows_npm_scripts_and_make_targets(self):
        scripts = {("", "check"): "npm run hygiene", ("", "hygiene"): "knip --strict"}
        recipes = {"lint": "\truff check .\n"}
        text = "\n".join(hygiene._expand("/nonexistent", set(), "npm run check && make lint", scripts, recipes))
        self.assertIn("knip --strict", text)
        self.assertIn("ruff check", text)


if __name__ == "__main__":
    unittest.main()
