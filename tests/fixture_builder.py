"""Build the regression fixtures (regression-fixtures/*.json) into real git repositories at test time.

Fixture repos are generated, not committed, so nested .git folders never enter this repository and the
fixtures' own CI files, hooks and ADRs can't be mistaken for this repository's.
"""

import json
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE_DIR = os.path.join(ROOT, "regression-fixtures")
GIT_ENV = {
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.com",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.com",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def fixture_names():
    return sorted(f[:-5] for f in os.listdir(FIXTURE_DIR) if f.endswith(".json"))


def load(name):
    with open(os.path.join(FIXTURE_DIR, name + ".json")) as fh:
        return json.load(fh)


# Built at run time so this repository never holds a string that looks like a real key.
PLACEHOLDERS = {
    "@@FAKE_AWS_KEY@@": "AKIA" + "QWERTYUIOPASDFGH",
    "@@AWS_DOCS_KEY@@": "AKIA" + "IOSFODNN7" + "EXAMPLE",
    "@@FAKE_GOOGLE_KEY@@": "AIza" + "QWERTYUIOP" * 3 + "QWERT",
    "@@FAKE_SECRET@@": "QWERTYUIOP" * 3,
}


def _write(dest, rel, text, append=False):
    for name, value in PLACEHOLDERS.items():
        text = text.replace(name, value)
    path = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a" if append else "w") as fh:
        fh.write(text)


def _lines(spec):
    return "".join(spec["line"].replace("{i}", str(i)) + "\n" for i in range(spec["count"]))


def _git(dest, *args):
    env = dict(os.environ, **GIT_ENV)
    subprocess.run(["git", "-C", dest] + list(args), check=True, capture_output=True, env=env)


def build(name, dest):
    """Write the fixture's files and replay its history as commits. Returns dest."""
    spec = load(name)
    os.makedirs(dest, exist_ok=True)
    _git(dest, "init", "-q", "-b", "main")
    for rel, text in sorted(spec["files"].items()):
        _write(dest, rel, text)
    for g in spec.get("generate", []):
        _write(dest, g["path"], _lines(g))
    for step in spec["history"]:
        for rel, text in sorted(step.get("files", {}).items()):
            _write(dest, rel, text)
        for g in step.get("append", []):
            _write(dest, g["path"], _lines(g), append=True)
        _git(dest, "add", "-A")
        _git(dest, "commit", "-q", "--allow-empty", "-m", step["message"])
    return dest
