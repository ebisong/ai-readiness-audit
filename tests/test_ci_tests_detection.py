"""Which CI files run tests: decided from the commands they run, never from names, comments or printed text."""

import multiprocessing
import os
import tempfile
import unittest

from aira.citests import ci_files_running_tests
from aira.secrets import _looks_private

STEP = "on: push\njobs:\n  a:\n    runs-on: x\n    steps:\n      - run: |\n%s\n"
CI = ".github/workflows/ci.yml"


def runs_tests(ci_text, path=CI, **files):
    """True when the CI file counts as running tests. Extra files are given as {path: text}."""
    files = dict(files.get("files", {}), **{path: ci_text})
    with tempfile.TemporaryDirectory() as repo:
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(repo, rel)) or repo, exist_ok=True)
            with open(os.path.join(repo, rel), "w") as fh:
                fh.write(text)
        names = sorted(files)
        return ci_files_running_tests(repo, names, set(names), [path]) == [path]


def step(command, files=None):
    return runs_tests(STEP % "\n".join("          " + ln for ln in command.splitlines()), files=files or {})


def package(**scripts):
    body = ", ".join('"%s": "%s"' % (k.replace("_", ":"), v) for k, v in scripts.items())
    return {"package.json": '{"scripts": {%s}}' % body}


class Commands(unittest.TestCase):
    def test_commands_that_run_tests(self):
        for cmd in (
            "node --test",
            "node --import tsx --test src",
            "sbt test",
            "sbt clean coverage test",
            "php artisan test",
            "ng test --watch=false",
            "xcodebuild -scheme App \\\n  -destination 'platform=iOS' \\\n  test",
            "hatch run test",
            "hatch run cov:test",
            "pdm run test",
            "task test",
            "deno task test",
            "npm test",
            "bun test",
            "npm t",
            "yarn workspace web test",
            "pnpm --filter web test:unit",
            "npx nx affected --target=test",
            "turbo run lint test",
            'npm test -- --grep "add user"',
            "pytest tests/install/test_cli.py",
            "pytest -k install",
            "go test ./internal/install",
            "cargo +nightly test --all",
            "python -m pytest",
            "uv run coverage run -m pytest",
            "CI=1 ./node_modules/.bin/jest",
            "docker compose run --rm api pytest",
            "pip install pytest && pytest",
            "if [ -f x ]; then npm test; fi",
            'bash -c "npm ci && npm test"',
            "./gradlew :app:testDebugUnitTest",
            "mvn -B verify",
            "bash scripts/tests-start.sh",
            "make test",
        ):
            self.assertTrue(step(cmd), cmd)

    def test_commands_that_do_not_run_tests(self):
        for cmd in (
            "npm run build # npm test",
            'echo "skipping npm test; npm test"',
            "echo 'a && pytest'",
            "npm i --save-dev jest",
            "npm --prefix web install jest",
            "sudo pip install -U pytest",
            "python -m pip install pytest",
            "uv pip install pytest",
            "yarn add -D vitest",
            "go install gotest.tools/gotestsum",
            "command -v pytest || pip install pytest",
            "cat jest.config.js",
            "npx eslint tests",
            "git add tests",
            "./gradlew assemble -x test",
            "mvn package -DskipTests",
            "cat <<EOF > notes.txt\nnpm test\nEOF",
        ):
            self.assertFalse(step(cmd), cmd)


class Scripts(unittest.TestCase):
    def test_a_script_is_judged_by_what_it_runs(self):
        placeholder = package(test='echo \\"Error: no test specified\\" && exit 1')
        self.assertFalse(step("npm test", placeholder))
        self.assertTrue(step("npm test", package(test="node run.js")))
        self.assertFalse(step("npm run test:types", package(test_types="tsc --noEmit")))
        self.assertTrue(step("npm run ci", package(ci="npm run lint && npm run unit", lint="eslint .", unit="vitest run")))
        self.assertFalse(step("npm test", package(test="npm run lint", lint="eslint .")))

    def test_a_package_manager_command_is_not_a_script_with_the_same_name(self):
        scripts = package(ci="vitest run", install="vitest run", build="next build")
        self.assertFalse(step("npm ci --no-audit\nyarn install\nnpm run build", scripts))
        self.assertTrue(step("npm run ci", scripts))

    def test_a_command_behind_a_wrapper_script_is_followed(self):
        scripts = package(env="dotenv -e .env --", unit="vitest run", build="next build")
        self.assertTrue(step("npm run env -- npm run unit -w web", scripts))
        self.assertFalse(step("npm run env -- npm run build -w tests", scripts))
        self.assertTrue(step("doppler run -- npm run unit", scripts))

    def test_the_whole_script_is_read(self):
        self.assertTrue(step("npm run verify", package(verify="echo %s && pytest" % ("x" * 200))))

    def test_a_script_that_calls_itself_ends(self):
        self.assertFalse(step("npm run a", package(a="npm run b", b="npm run a")))

    def test_make_targets_and_their_prerequisites_are_followed(self):
        self.assertTrue(step("make ci", {"Makefile": "ci: lint unit\nlint:\n\truff .\nunit:\n\t@$(GO) test ./...\n"}))
        self.assertFalse(step("make test", {"Makefile": "test:\n\t@echo none yet\n"}))

    def test_repository_files_are_followed(self):
        self.assertTrue(step("./ci/check.sh", {"ci/check.sh": "#!/bin/sh\nset -e\npytest -q\n"}))
        self.assertFalse(step("./ci/check.sh", {"ci/check.sh": "# pytest\nruff .\n"}))
        self.assertTrue(step("python ci/check.py", {"ci/check.py": 'run(["python3", "-m", "unittest"])\n'}))
        self.assertFalse(step("python ci/check.py", {"ci/check.py": 'print("now run npm test")\n'}))

    def test_local_actions_are_followed(self):
        action = {".github/actions/check/action.yml": "runs:\n  using: composite\n  steps:\n    - run: npm test\n      shell: bash\n"}
        self.assertTrue(runs_tests(STEP.split("      - run")[0] + "      - uses: ./.github/actions/check\n", files=action))


HOSTILE = {
    "many flags": (CI, STEP % ("          go " + "-a " * 200)),
    "nested containers": (CI, STEP % ("          docker run " + "sh " * 200)),
    "nested wrappers": (CI, STEP % ("          x " + "-- x " * 3000)),
    "open expressions": (CI, STEP % ("          " + "${{" * 100000)),
    "blank lines after sh": ("Jenkinsfile", "sh" + "\n" * 200000),
    "one very long command": (CI, STEP % ("          " + "go -a " * 150000)),
    "many prefixes": (CI, STEP % ("          " + "sudo " * 190000)),
    "many scripts": (CI, STEP % ("          " + "./a.sh;" * 100000)),
    "many Cypress steps": (CI, "runTests: false\n" + "uses: cypress-io/github-action\n" * 20000),
    "open templates": ("secrets.yaml", "a: " + "${" * 400000),
    "escaped quotes": ("Jenkinsfile", 'sh "\\" ' * 50000),
}


def _measure_hostile(name):
    path, text = HOSTILE[name]
    runs_tests(text, path)
    _looks_private(path, text)
    runs_tests(STEP % "          python a.py", files={"a.py": '\\"' * 100000})


class HostileInput(unittest.TestCase):
    def test_a_strange_ci_file_cannot_hang_or_stop_the_audit(self):
        for name in HOSTILE:
            p = multiprocessing.Process(target=_measure_hostile, args=(name,))
            p.start()
            p.join(10)
            hung = p.is_alive()
            p.kill()
            p.join()
            self.assertFalse(hung, name + " took over 10 seconds")
            self.assertEqual(p.exitcode, 0, name)

    def test_a_long_chain_of_make_targets_ends(self):
        rules = "".join("t%d: t%d\n" % (i, i + 1) for i in range(3000))
        self.assertFalse(step("make t0", {"Makefile": rules}))


class CiFormats(unittest.TestCase):
    def test_a_called_workflow_does_not_count_for_its_caller(self):
        called = {".github/workflows/unit.yml": STEP % "          npm test"}
        self.assertFalse(runs_tests("on: push\njobs:\n  a:\n    uses: ./.github/workflows/unit.yml\n", files=called))

    def test_cypress_action_counts_unless_tests_are_turned_off(self):
        base = STEP.split("      - run")[0] + "      - name: UI\n        uses: cypress-io/github-action@v6\n"
        self.assertTrue(runs_tests(base))
        self.assertFalse(runs_tests(base + "        with:\n          runTests: false\n"))
        self.assertTrue(runs_tests(base + "        with:\n          runTests: false\n      - uses: cypress-io/github-action@v6\n"))

    def test_job_names_outside_github_do_not_count(self):
        for path, text in {
            ".gitlab-ci.yml": "stages: [test]\njest:\n  stage: test\n  script:\n    - npm run build\n",
            ".circleci/config.yml": "jobs:\n  pytest:\n    steps:\n      - run:\n          name: npm test\n          command: npm run build\n",
            "Jenkinsfile": "stage('npm test') {\n  sh 'npm run build'\n  // sh 'npm test'\n}\n",
            "azure-pipelines.yml": "steps:\n- script: npm run build\n  displayName: npm test\n",
        }.items():
            self.assertFalse(runs_tests(text, path), path)

    def test_commands_outside_github_count(self):
        for path, text in {
            ".gitlab-ci.yml": "unit:\n  script:\n    - npm ci\n    - |\n      cd web\n      npm test\n",
            ".circleci/config.yml": "jobs:\n  a:\n    steps:\n      - run:\n          name: x\n          command: |\n            npm test\n",
            "Jenkinsfile": 'stage("x") {\n  sh """\n    npm ci\n    npm test\n  """\n}\n',
            "azure-pipelines.yml": "steps:\n- script: |\n    npm test\n",
            "bitbucket-pipelines.yml": "pipelines:\n  default:\n    - step:\n        script:\n          - npm test\n",
            ".travis.yml": "language: python\nscript: pytest\n",
            ".buildkite/pipeline.yml": 'steps:\n  - label: x\n    command: "npm test"\n',
            "cloudbuild.yaml": "steps:\n- name: node\n  entrypoint: npm\n  args: ['test']\n",
            "appveyor.yml": "test_script:\n  - cmd: npm test\n",
        }.items():
            self.assertTrue(runs_tests(text, path), path)


if __name__ == "__main__":
    unittest.main()
