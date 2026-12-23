"""The audit reads other people's repositories, so no file may hang it or stop it."""

import multiprocessing
import os
import tempfile
import unittest

from aira.ciparse import parse_ci_gates
from aira.secrets import _looks_private
from aira.sourcetext import executed_commands, only_prints

from tests.test_ci_tests_detection import CI, STEP, runs_tests, step

SOFT = "jobs:\n  a:\n    steps:\n      - name: x\n        continue-on-error: true\n        run: %s\n"
HOSTILE = {
    "many flags": (CI, STEP % ("          go " + "-a " * 200)),
    "one very long shell flag": (CI, STEP % ("          bash -" + "c" * 900000 + "1 x")),
    "nested containers": (CI, STEP % ("          docker run " + "sh " * 200)),
    "nested wrappers": (CI, STEP % ("          x " + "-- x " * 3000)),
    "open expressions": (CI, STEP % ("          " + "${{" * 100000)),
    "blank lines after sh": ("Jenkinsfile", "sh" + "\n" * 200000),
    "one very long command": (CI, STEP % ("          " + "go -a " * 150000)),
    "many prefixes": (CI, STEP % ("          " + "sudo " * 190000)),
    "many scripts": (CI, STEP % ("          " + "./a.sh;" * 100000)),
    "many Cypress steps": (CI, "runTests: false\n" + "uses: cypress-io/github-action\n" * 20000),
    "open templates": ("secrets.yaml", "a: " + "${" * 400000),
    "open expressions in a cache command": (CI, SOFT % ("gh cache delete " + "${{" * 60000)),
    "escaped quotes": ("Jenkinsfile", 'sh "\\" ' * 50000),
}


def _measure_hostile(name):
    path, text = HOSTILE[name]
    runs_tests(text, path)
    _looks_private(path, text)
    with tempfile.TemporaryDirectory() as repo:
        os.makedirs(os.path.join(repo, ".github", "workflows"))
        with open(os.path.join(repo, CI), "w") as fh:
            fh.write(text)
        parse_ci_gates(repo, [CI])
    runs_tests(STEP % "          python a.py", files={"a.py": '\\"' * 100000})


PACKAGES = {"package.json": '{"scripts": {"test": "jest"}}'}
GAP = " " * 190000
HOSTILE_SOURCES = {
    "gap after for": "for" + GAP,
    "gap in a for-of loop": "for (const" + GAP,
    "gap after a name": "a" + GAP + "=" + GAP,
    "gap in a function": "def f" + GAP + "(",
    "blank lines": "for\n" + "\n" * 190000,
    "many strings in a call": "run(" + '"a", ' * 40000 + ")",
    "many strings in a list": "run([" + '"a", ' * 40000 + "])",
    "many loops": "for a in b\n" * 17000,
}


def _measure_hostile_source(name):
    for path in ("a.py", "a.js"):
        executed_commands(path, 'run(a)\nx = ["a", "b"]\n' + HOSTILE_SOURCES[name])
        only_prints(path, HOSTILE_SOURCES[name])


class HostileInput(unittest.TestCase):
    def test_a_strange_ci_file_cannot_hang_or_stop_the_audit(self):
        for measure, name in [(_measure_hostile, n) for n in HOSTILE] + [(_measure_hostile_source, n) for n in HOSTILE_SOURCES]:
            p = multiprocessing.Process(target=measure, args=(name,))
            p.start()
            p.join(10)
            hung = p.is_alive()
            p.kill()
            p.join()
            self.assertFalse(hung, name + " took over 10 seconds")
            self.assertEqual(p.exitcode, 0, name)

    def test_a_folder_outside_the_repository_ends(self):
        for folder in ("/app", "/", "../..", "//x"):
            p = multiprocessing.Process(target=step, args=("npm --prefix %s test\ncd %s && npm test" % (folder, folder), PACKAGES))
            p.start()
            p.join(10)
            hung = p.is_alive()
            p.kill()
            self.assertFalse(hung, folder)

    def test_a_long_chain_of_shell_scripts_ends(self):
        for name in ("test%d.sh", "ci/run%d.sh"):
            files = {name % i: "bash %s\n" % (name % (i + 1)) for i in range(400)}
            files["package.json"] = '{"scripts": {"test": "bash %s"}}' % (name % 0)
            self.assertFalse(step("npm test", {**files, name % 400: "echo\n"}), name)

    def test_a_long_chain_of_make_targets_ends(self):
        rules = "".join("t%d: t%d\n" % (i, i + 1) for i in range(3000))
        self.assertFalse(step("make t0", {"Makefile": rules}))


if __name__ == "__main__":
    unittest.main()
