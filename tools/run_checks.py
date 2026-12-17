#!/usr/bin/env python3
"""Run every check this repository promises, then fail if any expected check is missing, skipped or failing.

CI and the pre-commit hook both run this through scripts/check.sh. A tool that isn't installed
counts as a failure, never as a skip: install them with make setup.

Usage: python3 tools/run_checks.py [--list]
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable or "python3"

EXPECTED = [
    ("ruff-lint", ["ruff", "check", "."]),
    ("ruff-format", ["ruff", "format", "--check", "."]),
    ("vulture-dead-code", ["vulture"]),
    ("architecture", [PY, "tools/arch_check.py"]),
    ("size-budget", [PY, "tools/size_budget.py"]),
    ("wiring", [PY, "tools/verify_wiring.py"]),
    ("unit-and-regression-tests", [PY, "-m", "unittest", "discover", "-s", "tests", "-t", "."]),
]


def run(check_id, cmd):
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    except FileNotFoundError:
        return {"id": check_id, "status": "missing", "output": "%s is not installed (run make setup)" % cmd[0]}
    return {"id": check_id, "status": "pass" if p.returncode == 0 else "fail", "output": (p.stdout + p.stderr).strip()}


def guard(results, expected=None):
    """Problems if any expected check did not run, ran twice, or did not pass."""
    expected = [c for c, _ in EXPECTED] if expected is None else expected
    ran = [r["id"] for r in results]
    problems = ["expected check '%s' did not run" % c for c in expected if c not in ran]
    problems += ["unexpected check '%s'" % c for c in ran if c not in expected]
    problems += ["check '%s' ran %d times" % (c, ran.count(c)) for c in sorted(set(ran)) if ran.count(c) > 1]
    problems += [
        "check '%s' %s" % (r["id"], "was skipped (tool missing)" if r["status"] == "missing" else r["status"] + "ed") for r in results if r["status"] != "pass"
    ]
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--list" in argv:
        print("\n".join(c for c, _ in EXPECTED))
        return 0
    results = []
    for check_id, cmd in EXPECTED:
        r = run(check_id, cmd)
        results.append(r)
        print("[%s] %s" % (r["status"].upper(), check_id))
        if r["status"] != "pass" or check_id == "size-budget":
            print("\n".join("    " + line for line in r["output"].splitlines()[-40:]))
    problems = guard(results)
    for p in problems:
        print("guard: " + p)
    print("guard: %s (%d of %d expected checks passed)" % ("FAIL" if problems else "ok", sum(r["status"] == "pass" for r in results), len(EXPECTED)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
