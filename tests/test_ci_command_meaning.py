"""What a command really does: modes that run no tests, make's default goal, and arguments that only look like shell."""

import unittest

from tests.test_ci_tests_detection import package, step


class CommandMeaning(unittest.TestCase):
    def test_modes_that_run_no_tests_do_not_count(self):
        for command in (
            "cargo test --no-run",
            "cargo nextest list",
            "pytest --collect-only",
            "python -m pytest --co -q",
            "npx jest --listTests",
            "npx playwright test --list",
            "vitest list",
            "go test -c ./pkg",
            "go test -list . ./...",
            "dotnet test --list-tests",
            "ctest -N",
            "gradle test --dry-run",
            "pytest --version",
            "docker run app pytest --collect-only",
        ):
            self.assertFalse(step(command), command)
        for script in ("jest --listTests", "cargo test --no-run"):
            self.assertFalse(step("npm test", package(test=script)), script)
        self.assertFalse(step("npm test -- --listTests", package(test="jest")))

    def test_the_same_tools_still_count_when_they_run(self):
        for command in (
            "cargo test --no-run && cargo test",
            "cargo nextest run",
            "pytest -c pytest.ini -n 4",
            "go test -count=1 ./...",
            "docker run -h ci app pytest",
            "npx jest --ci",
        ):
            self.assertTrue(step(command), command)

    def test_make_without_a_target_runs_the_default_goal(self):
        rules = ".PHONY: check lint\nCC := gcc\ncheck:\n\tpytest\nlint:\n\truff check .\n"
        for command in ("make", "make -j 4", "make -j4", "make CI=1"):
            self.assertTrue(step(command, {"Makefile": rules}), command)
        self.assertFalse(step("make", {"Makefile": "lint:\n\truff check .\ncheck:\n\tpytest\n"}))
        self.assertFalse(step("make", {"Makefile": ".DEFAULT_GOAL := lint\n" + rules}))
        self.assertTrue(step("make", {"Makefile": ".DEFAULT_GOAL = check\nlint:\n\truff check .\ncheck:\n\tpytest\n"}))
        self.assertTrue(step("just", {"justfile": "check:\n    pytest\n"}))
        self.assertFalse(step("make"))
        self.assertFalse(step("cd web && make", {"Makefile": rules, "web/Makefile": "all:\n\techo\n"}))

    def test_arguments_of_a_started_program_keep_their_boundaries(self):
        for body in (
            'subprocess.run(["echo", "no tests; pytest"])',
            'subprocess.run(["echo", "a\\npytest"])',
            'cmd = ["echo", "no tests; pytest"]\nsubprocess.run(cmd)',
        ):
            self.assertFalse(step("python a.py", {"a.py": "import subprocess\n" + body + "\n"}), body)
        self.assertFalse(step("node a.js", {"a.js": 'spawnSync("echo", ["no tests; pytest"]);\n'}))
        self.assertFalse(step("ruby a.rb", {"a.rb": 'system("echo", "no tests; pytest")\n'}))

    def test_shell_text_passed_to_a_program_is_still_read(self):
        for body in (
            'subprocess.run("ruff . && pytest", shell=True)',
            'subprocess.run(["bash", "-c", "ruff . && pytest"])',
            'os.system("cd web && " + "pytest")',
            'CHECKS = ["ruff check .", "pytest -q"]\nfor c in CHECKS:\n    subprocess.run(c, shell=True)',
        ):
            self.assertTrue(step("python a.py", {"a.py": "import os, subprocess\n" + body + "\n"}), body)
        self.assertTrue(step("node a.js", {"a.js": 'spawnSync("npx", ["vitest", "run"]);\n'}))


if __name__ == "__main__":
    unittest.main()
