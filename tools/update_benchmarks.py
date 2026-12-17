#!/usr/bin/env python3
"""Write ai-readiness-audit/benchmarks.json from real runs, so the comparison strip never shows a made-up number.

Usage:
  python3 tools/update_benchmarks.py EXPRESS_STATS.json HONO_STATS.json
The well-guarded fixture is built and measured here; the two public repos come from stats files you produced
with collect_stats.py on fresh clones of expressjs/express and honojs/hono.
"""

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai-readiness-audit", "scripts"))
sys.path.insert(0, ROOT)

from aira.main import collect  # noqa: E402

from tests import fixture_builder  # noqa: E402

OUT = os.path.join(ROOT, "ai-readiness-audit", "benchmarks.json")


def entry(name, label, d):
    s = d["scores"]
    return {
        "name": name,
        "label": label,
        "score": s["overall_score_out_of_100"],
        "grade": s["grade"],
        "enforcement": s["enforcement_score_out_of_100"],
        "helper_version": d["helper_version"],
        "commit": d.get("head_commit"),
        "commit_date": (d.get("git") or {}).get("newest_commit_date"),
    }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 2
    express, hono = (json.load(open(p)) for p in argv)
    tmp = tempfile.mkdtemp()
    try:
        fixture = collect(fixture_builder.build("f6-well-guarded", os.path.join(tmp, "f6")), 500)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    data = {
        "note": "Public repos measured with this helper version on the commits shown; the well-guarded fixture is a synthetic repository "
        "in regression-fixtures/ built to follow the method, labelled as such.",
        "benchmarks": [
            entry("expressjs/express", "public repo", express),
            entry("honojs/hono", "public repo", hono),
            entry("Well-guarded fixture", "synthetic fixture, measured", fixture),
        ],
    }
    with open(OUT, "w") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    print("wrote " + os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
