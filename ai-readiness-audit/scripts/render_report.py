#!/usr/bin/env python3
"""ai-readiness-audit: render the measured JSON into ai-readiness-report.html and ai-readiness-report.md.

Standard library only. Deterministic: the same stats (and explanations) give byte-identical output.
The HTML is one offline file with inline CSS and no external requests.

Usage:
  python3 render_report.py --stats /tmp/ai-readiness-stats.json [--explanations notes.json]
                           [--html ai-readiness-report.html] [--md ai-readiness-report.md]

explanations.json (optional, written by Claude, never changes scores):
  {"summary": "...", "areas": {"<area key>": "..."}, "spot_checks": [{"area": "...", "note": "..."}],
   "next_steps": ["..."]}
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aira.render_html import render_html  # noqa: E402
from aira.render_md import render_md  # noqa: E402
from aira.report_model import build_model, load_benchmarks, load_json  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render the AI-readiness report as HTML and Markdown.")
    ap.add_argument("--stats", required=True, help="JSON written by collect_stats.py")
    ap.add_argument("--explanations", help="optional JSON with Claude's written explanations")
    ap.add_argument("--html", default="ai-readiness-report.html")
    ap.add_argument("--md", default="ai-readiness-report.md")
    ap.add_argument("--note", help="optional line shown under the title, e.g. to label a sample report")
    a = ap.parse_args(argv)
    d = load_json(a.stats)
    if "scores" not in d:
        print("stats file has no scores (helper error: %s)" % d.get("error"), file=sys.stderr)
        return 2
    m = build_model(d, load_json(a.explanations) if a.explanations else None, load_benchmarks(SKILL_DIR), a.note)
    for path, text in ((a.html, render_html(m)), (a.md, render_md(m))):
        if path:
            with open(path, "w") as fh:
                fh.write(text)
            print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
