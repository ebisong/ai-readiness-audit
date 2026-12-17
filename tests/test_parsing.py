"""Unit tests for workflow parsing, allow-failure classification, generated files and product scope."""

import os
import shutil
import tempfile
import unittest

from aira.ciparse import classify_allow_failure
from aira.common import NON_PRODUCT_KEEP_SCRIPTS_RE, NON_PRODUCT_RE, product_filter
from aira.generated import gitattributes_generated, parse_gitattributes
from aira.workflows import workflow_steps, workflow_triggers

WF = """name: ci
on:
  pull_request:
    branches: [main]
  schedule:
    - cron: '0 1 * * *'
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Lint
        run: npm run lint
      - name: Post comment
        continue-on-error: true
        run: gh pr comment 1 --body done
"""


class Workflows(unittest.TestCase):
    def test_triggers_ignore_nested_keys(self):
        self.assertEqual(sorted(workflow_triggers(WF)), ["pull_request", "schedule"])

    def test_steps_have_job_name_line_and_flags(self):
        steps = workflow_steps(".github/workflows/ci.yml", WF)
        runs = [(s["job"], s["name"], s["line"], s["continue_on_error"]) for s in steps if s["run"]]
        self.assertEqual(runs, [("lint", "Lint", 12, False), ("lint", "Post comment", 14, True)])

    def test_reporting_step_allowed_to_fail_is_informational(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, ".github", "workflows"))
            with open(os.path.join(d, ".github", "workflows", "ci.yml"), "w") as fh:
                fh.write(WF)
            gate, info = classify_allow_failure(d, [".github/workflows/ci.yml"])
            self.assertEqual(gate, [])
            self.assertEqual([e["step"] for e in info], ["Post comment"])
        finally:
            shutil.rmtree(d)


class GeneratedAndScope(unittest.TestCase):
    def test_gitattributes_generated_patterns(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, ".gitattributes"), "w") as fh:
                fh.write("dist/** linguist-generated=true\n*.snap -diff\n")
            rules = parse_gitattributes(d, [".gitattributes"])
            self.assertTrue(gitattributes_generated("dist/app.js", rules)[0])
            self.assertTrue(gitattributes_generated("src/__snapshots__/a.snap", rules)[0])
            self.assertFalse(gitattributes_generated("src/app.js", rules)[0])
        finally:
            shutil.rmtree(d)

    def test_scripts_dir_is_product_only_without_a_source_root(self):
        sizes = {"scripts/pkg/a.py": 200, "scripts/pkg/b.py": 200, "tools/c.py": 50}
        self.assertIs(product_filter(list(sizes), sizes), NON_PRODUCT_KEEP_SCRIPTS_RE)
        sizes2 = dict(sizes, **{"src/app.ts": 10})
        self.assertIs(product_filter(list(sizes2), sizes2), NON_PRODUCT_RE)


if __name__ == "__main__":
    unittest.main()
