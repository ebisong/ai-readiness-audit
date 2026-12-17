"""The HTML and Markdown reports are offline, deterministic and carry the required lines."""

import json
import os
import re
import shutil
import tempfile
import unittest

import render_report
from aira.main import collect
from aira.render_html import render_html
from aira.report_model import CTA_LINKEDIN, CTA_SITE, TRUST_LINE, build_model, load_benchmarks

from tests import fixture_builder as fb

SKILL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ai-readiness-audit")


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        repo = os.path.join(cls.tmp, "repo")
        fb.build("f5-hygiene", repo)
        cls.stats = os.path.join(cls.tmp, "stats.json")
        with open(cls.stats, "w") as fh:
            json.dump(collect(repo, 500), fh)
        cls.notes = os.path.join(cls.tmp, "notes.json")
        with open(cls.notes, "w") as fh:
            json.dump({"summary": "<script>alert(1)</script> plain words", "areas": {"tests": "Cited tests.test_files."}}, fh)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def render(self, name):
        html, md = os.path.join(self.tmp, name + ".html"), os.path.join(self.tmp, name + ".md")
        self.assertEqual(render_report.main(["--stats", self.stats, "--explanations", self.notes, "--html", html, "--md", md]), 0)
        return open(html).read(), open(md).read()

    def test_byte_identical_across_runs(self):
        self.assertEqual(self.render("a"), self.render("b"))

    def test_html_is_offline_and_complete(self):
        html, _ = self.render("c")
        self.assertNotRegex(html, r"""(src|href)=["']?(https?:)?//(?!bisongventures\.com|www\.linkedin\.com/in/ebanbisong)""")
        self.assertNotIn("<link", html)
        self.assertNotRegex(html, r"@import|url\(")
        for needle in (
            TRUST_LINE,
            CTA_SITE,
            CTA_LINKEDIN,
            "window.print()",
            "@media print",
            "One-page summary",
            "Top 3 risks",
            "Fix plan",
            "How this compares",
            "Enforcement score",
        ):
            self.assertIn(needle, html)
        self.assertEqual(len(re.findall(r'class="pill (green|amber|red)"', html)), 3)

    def test_claude_text_is_escaped_and_labelled(self):
        html, md = self.render("d")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Claude&#x27;s summary of the measured data", html)
        self.assertIn("Claude's explanation of the measured data", md)

    def test_markdown_has_summary_plan_and_snippets(self):
        _, md = self.render("e")
        self.assertTrue(md.startswith("# AI-readiness report:"))
        for needle in ("## One-page summary", "### Top 3 risks", "## Fix plan with ready-to-paste fixes", TRUST_LINE, CTA_SITE):
            self.assertIn(needle, md)
        self.assertIn(chr(96) * 3, md)

    def test_benchmarks_are_labelled(self):
        bench = load_benchmarks(SKILL)
        self.assertTrue(bench["benchmarks"])
        for b in bench["benchmarks"]:
            self.assertTrue(b["label"] and b["helper_version"] and isinstance(b["score"], int))
        with open(self.stats) as fh:
            m = build_model(json.load(fh), None, bench)
        self.assertIn("synthetic", render_html(m))


if __name__ == "__main__":
    unittest.main()
