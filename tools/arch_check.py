#!/usr/bin/env python3
"""Architecture check for the skill's own code (docs/adr/0002-module-boundaries.md).

Fails when a module:
  - imports anything outside the Python standard library (the skill must run with no installs),
  - imports a network module (the audit must never send data anywhere),
  - starts processes outside the two modules allowed to (git reads, and the opt-in knip run),
  - imports across layers against the allowed direction (measure -> score -> report),
  - is not assigned to a layer (a new module needs a decision, not a silent default).

Usage: python3 tools/arch_check.py [PACKAGE_DIR]
"""

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PKG = os.path.join(ROOT, "ai-readiness-audit", "scripts", "aira")

LAYERS = {
    "measure": {
        "common",
        "gitstats",
        "flow",
        "secrets",
        "generated",
        "workflows",
        "ciparse",
        "citrace",
        "citests",
        "cicommands",
        "ciyaml",
        "shell",
        "sourcetext",
        "packages",
        "testcommands",
        "inlinetests",
        "agent_hooks",
        "signals",
        "method_signals",
        "repo_docs",
        "hygiene",
        "knip_run",
        "raw",
    },
    "score": {
        "checks",
        "score_base",
        "score_method",
        "fixes",
        "risks",
        "hold_up",
        "fix_snippets",
        "fix_library_gates",
        "fix_library_arch",
        "fix_library_env",
        "fix_library_guidance",
        "fix_library_flow",
    },
    "report": {"report_model", "render_html", "render_css", "render_md", "render_flow"},
    "entry": {"main", "__init__"},
}
# A layer may import from itself and the layers listed here. The report layer works only from the JSON.
ALLOWED = {"measure": {"measure"}, "score": {"score"}, "report": {"report"}, "entry": {"measure", "score", "entry"}}
NETWORK = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "ftplib",
    "smtplib",
    "poplib",
    "imaplib",
    "telnetlib",
    "xmlrpc",
    "asyncio",
    "socketserver",
    "webbrowser",
    "requests",
    "httpx",
    "aiohttp",
}
PROCESS_ALLOWED = {"common", "knip_run"}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) or {
    "argparse",
    "ast",
    "collections",
    "datetime",
    "html",
    "json",
    "os",
    "re",
    "shutil",
    "statistics",
    "subprocess",
    "sys",
}


def layer_of(mod):
    return next((name for name, mods in LAYERS.items() if mod in mods), None)


def imports(path):
    """Yield (lineno, top-level module, relative module or None) for each import in a file."""
    tree = ast.parse(open(path).read(), filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".")[0], None
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                yield node.lineno, None, (node.module or "").split(".")[0]
            else:
                yield node.lineno, node.module.split(".")[0], None


def check(pkg_dir):
    problems = []
    for fname in sorted(os.listdir(pkg_dir)):
        if not fname.endswith(".py"):
            continue
        mod = fname[:-3]
        here = layer_of(mod)
        rel = "%s/%s" % (os.path.basename(pkg_dir), fname)
        if here is None:
            problems.append("%s: module is not assigned to a layer in tools/arch_check.py (record the decision in docs/adr/0002)" % rel)
            continue
        for line, top, local in imports(os.path.join(pkg_dir, fname)):
            where = "%s:%d" % (rel, line)
            if local is not None:
                there = layer_of(local)
                if there is None:
                    problems.append("%s: imports .%s, which is not assigned to a layer" % (where, local))
                elif there not in ALLOWED[here]:
                    problems.append("%s: %s layer must not import the %s layer (.%s)" % (where, here, there, local))
                continue
            if top in NETWORK:
                problems.append("%s: network module '%s' is forbidden; the audit never sends data" % (where, top))
            elif top not in STDLIB:
                problems.append("%s: '%s' is not in the standard library; the skill must run with no installs" % (where, top))
            elif top == "subprocess" and mod not in PROCESS_ALLOWED:
                problems.append("%s: only %s may start processes" % (where, ", ".join(sorted(PROCESS_ALLOWED))))
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    pkg = argv[0] if argv else DEFAULT_PKG
    problems = check(pkg)
    for p in problems:
        print("arch: " + p)
    print("arch: %d problem(s) in %s" % (len(problems), os.path.relpath(pkg, ROOT)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
