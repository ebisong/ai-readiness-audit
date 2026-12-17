#!/usr/bin/env python3
"""Guard that the checks are wired in and can't be skipped.

Fails when CI does not run scripts/check.sh on pull requests and pushes, when any CI step may fail
without failing the build (continue-on-error, || true), or when the pre-commit hook or make check
does not call scripts/check.sh. Parses the workflow with the audit's own parser.

Usage: python3 tools/verify_wiring.py [ROOT]
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ai-readiness-audit", "scripts"))

from aira.workflows import workflow_steps, workflow_triggers  # noqa: E402

ENTRY = "scripts/check.sh"


def read(root, rel):
    p = os.path.join(root, rel)
    return open(p).read() if os.path.exists(p) else None


def verify(root):
    problems = []
    wf = ".github/workflows/ci.yml"
    text = read(root, wf)
    if text is None:
        return ["%s is missing" % wf]
    trig = workflow_triggers(text)
    for t in ("pull_request", "push"):
        if t not in trig:
            problems.append("%s does not run on %s" % (wf, t))
    steps = workflow_steps(wf, text)
    if not any(ENTRY in s["run"] for s in steps):
        problems.append("%s has no step that runs %s" % (wf, ENTRY))
    for s in steps:
        if s["continue_on_error"] or s["allow_failure"]:
            problems.append("%s:%s step '%s' is allowed to fail" % (wf, s["line"], s["name"] or s["run"][:40]))
        if re.search(r"\|\|\s*(true|:)", s["run"]):
            problems.append("%s:%s step '%s' swallows failures with || true" % (wf, s["line"], s["name"] or s["run"][:40]))
    hook = read(root, ".githooks/pre-commit")
    if hook is None or ENTRY not in hook:
        problems.append(".githooks/pre-commit does not call %s" % ENTRY)
    make = read(root, "Makefile") or ""
    m = re.search(r"(?m)^check:[^\n]*\n((?:\t[^\n]*\n?)*)", make)
    if not m or ENTRY not in m.group(1):
        problems.append("make check does not call %s" % ENTRY)
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    problems = verify(argv[0] if argv else ROOT)
    for p in problems:
        print("wiring: " + p)
    print("wiring: %d problem(s)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
