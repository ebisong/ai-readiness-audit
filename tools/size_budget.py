#!/usr/bin/env python3
"""File-size budget for this repository: warn above 300 lines, fail above 500.

Counts tracked text files (Python, shell, YAML, TOML, Markdown). Skips fixtures, generated examples,
assets and anything marked linguist-generated in .gitattributes.

Usage: python3 tools/size_budget.py [ROOT]
"""

import fnmatch
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOFT, HARD = 300, 500
EXTENSIONS = (".py", ".sh", ".yml", ".yaml", ".toml", ".md")
SKIP_PREFIXES = ("regression-fixtures/", "tests/fixtures/", "examples/", "assets/", "ai-readiness-audit/examples/")


def tracked_files(root):
    try:
        out = subprocess.run(["git", "-C", root, "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True, check=True).stdout
        return sorted(out.splitlines())
    except (OSError, subprocess.CalledProcessError):
        found = []
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d != ".git"]
            found += [os.path.relpath(os.path.join(dp, f), root) for f in fn]
        return sorted(found)


def generated_patterns(root):
    path = os.path.join(root, ".gitattributes")
    if not os.path.exists(path):
        return []
    pats = []
    for line in open(path):
        parts = line.split()
        if len(parts) > 1 and any(a in ("linguist-generated", "linguist-generated=true", "-diff") for a in parts[1:]):
            pats.append(parts[0])
    return pats


def check(root, files=None):
    files = tracked_files(root) if files is None else files
    gen = generated_patterns(root)
    warnings, failures = [], []
    for f in files:
        if not f.endswith(EXTENSIONS) or f.startswith(SKIP_PREFIXES) or any(fnmatch.fnmatch(f, p) for p in gen):
            continue
        p = os.path.join(root, f)
        if not os.path.isfile(p):
            continue
        with open(p, errors="replace") as fh:
            n = sum(1 for _ in fh)
        if n > HARD:
            failures.append((f, n))
        elif n > SOFT:
            warnings.append((f, n))
    return warnings, failures


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = argv[0] if argv else ROOT
    warnings, failures = check(root)
    for f, n in warnings:
        print("size: warn %s has %d lines (soft budget %d)" % (f, n, SOFT))
    for f, n in failures:
        print("size: FAIL %s has %d lines (hard budget %d)" % (f, n, HARD))
    print("size: %d over soft budget, %d over hard budget" % (len(warnings), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
