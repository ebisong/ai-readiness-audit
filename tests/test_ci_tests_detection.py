"""Which CI files run tests: decided from the commands they run, never from names, comments or printed text."""

import os
import tempfile
import unittest

from aira.citests import ci_files_running_tests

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
            'echo "matrix<<EOF" >> "$GITHUB_OUTPUT"\nnpm test',
            "# see <<EOF\npytest",
            "cat <<'EOF' > a\necho hi\nEOF\npytest",
            'grep x <<< "$Y"\npytest',
            "cat <<-EOF\n\thi\n\tEOF\npytest",
            "cat <<EOF\n EOF\nEOF\npytest",
            "timeout 60 pytest -q",
            "npx --package jest-cli jest",
            "uv run --extra dev pytest",
            ".venv/bin/python3.12 -m pytest",
            "python manage.py test",
            "php -d memory_limit=-1 vendor/bin/phpunit",
            "bundle exec rspec",
            "cargo nextest run",
            "yarn jest",
            "nyc --silent mocha",
            "$PY -m pytest",
            "npx start-server-and-test start http://localhost:3000 'npm test'",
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
            "cat <<EOF\n EOF\nnpm test\nEOF",
            "codecov --flag pytest",
            "npm run build jest",
            "mytool pytest",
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

    def test_a_test_script_that_runs_a_file_is_judged_by_the_file(self):
        scripts = package(test="node ci/check.js")
        prints = '// no tests yet\nconsole.log("add tests here");\nprocess.exit(1);\n'
        self.assertFalse(step("npm test", dict(scripts, **{"ci/check.js": prints})))
        self.assertTrue(step("npm test", dict(scripts, **{"ci/check.js": 'const { ok } = require("assert");\nok(run() === 1);\n'})))
        self.assertFalse(step("node scripts/test.js", {"scripts/test.js": prints}))

    def test_a_tool_name_passed_to_a_script_is_not_a_test_run(self):
        self.assertFalse(step("python ci/check.py pytest", {"ci/check.py": 'print("done")\n'}))
        self.assertFalse(step("python ci/check.py -- pytest", {"ci/check.py": 'print("done")\n'}))
        self.assertFalse(step("bash ci/check.sh pytest", {"ci/check.sh": "ruff check .\n"}))

    def test_a_test_script_that_only_prints_or_lints_does_not_count(self):
        self.assertFalse(step("npm test", package(test="node -e \\\"console.log('hello')\\\"")))
        self.assertFalse(step("npm test", package(test="python -c 'print(1); exit(1)'")))
        self.assertTrue(step("npm test", package(test='node -e \\"console.log(1); check()\\"')))
        self.assertTrue(step("npm test", package(test="node -e \\\"console.log(require('assert').strictEqual(1, 2))\\\"")))
        self.assertFalse(step("npm test", dict(package(test="bash ci/lint.sh"), **{"ci/lint.sh": "ruff check .\n"})))

    def test_the_selected_package_decides(self):
        files = {
            "package.json": '{"scripts": {"test": "vitest run"}}',
            "packages/api/package.json": '{"name": "@acme/api", "scripts": {"test": "echo none"}}',
            "packages/web/package.json": '{"name": "@acme/web", "scripts": {"test": "jest", "unit": "jest"}}',
        }
        for cmd in (
            "npm test --workspace api",
            "npm test -w @acme/api",
            "npm --prefix packages/api test",
            "npm test --workspace=api",
            "cd packages/api && npm test",
        ):
            self.assertFalse(step(cmd, files), cmd)
        for cmd in ("npm test", "yarn workspace @acme/web test", "pnpm --filter=web test", "pnpm -r test", "(cd packages/web; npm run unit)", "pnpm -w test"):
            self.assertTrue(step(cmd, files), cmd)
        wd = STEP % "          npm test" + "        working-directory: packages/%s\n"
        self.assertFalse(runs_tests(wd % "api", files=files))
        self.assertTrue(runs_tests(wd % "web", files=files))

    def test_a_script_that_calls_itself_ends(self):
        self.assertFalse(step("npm run a", package(a="npm run b", b="npm run a")))

    def test_make_targets_and_their_prerequisites_are_followed(self):
        self.assertTrue(step("make ci", {"Makefile": "ci: lint unit\nlint:\n\truff .\nunit:\n\t@$(GO) test ./...\n"}))
        self.assertFalse(step("make test", {"Makefile": "test:\n\t@echo none yet\n"}))

    def test_repeated_make_rules_are_combined(self):
        self.assertTrue(step("make ci", {"Makefile": "ci: unit\nci: lint\nunit:\n\tpytest\nlint:\n\truff check .\n"}))
        self.assertTrue(step("make ci", {"Makefile": "ci:\n\tpytest\nci: lint\nlint:\n\truff check .\n"}))

    def test_repository_files_are_followed(self):
        self.assertTrue(step("./ci/check.sh", {"ci/check.sh": "#!/bin/sh\nset -e\npytest -q\n"}))
        self.assertFalse(step("./ci/check.sh", {"ci/check.sh": "# pytest\nruff .\n"}))
        self.assertTrue(step("python ci/check.py", {"ci/check.py": 'run(["python3", "-m", "unittest"])\n'}))
        self.assertFalse(step("python ci/check.py", {"ci/check.py": 'print("now run npm test")\n'}))

    def test_only_strings_that_are_executed_count_in_other_languages(self):
        unrelated = 'NAMES = ["pytest", "-q"]\ncommand = ["echo", "done"]\nsubprocess.run(command)\n'
        for text in ('message = "pytest"\n', '"""Run pytest first."""\n', '# run(["pytest"])\n', 'NAMES = ["jest", "pytest"]\n', unrelated):
            self.assertFalse(step("python ci/check.py", {"ci/check.py": text}), text)
        for text in (
            'subprocess.run(\n    ["pytest", "-q"],\n    check=True,\n)\n',
            'CHECKS = [("unit", [PY, "-m", "unittest", "discover"])]\nfor name, cmd in CHECKS:\n    subprocess.run(cmd)\n',
            'os.system("npm ci && npm test")\n',
            'def check(name, cmd):\n    subprocess.run(cmd, check=True)\n\ncheck("unit", ["pytest", "-q"])\n',
            'STEPS = {"unit": ["pytest", "-q"]}\nfor step in STEPS.values():\n    cmd = step + extra\n    subprocess.run(cmd)\n',
            "import pytest\npytest.main()\n",
        ):
            self.assertTrue(step("python ci/check.py", {"ci/check.py": text}), text)
        loop = 'const steps = [["npm", "test"]];\nfor (const [bin, ...args] of steps) {\n  spawnSync(bin, args);\n}\n'
        self.assertTrue(step("node ci/check.mjs", {"ci/check.mjs": loop}))
        self.assertTrue(step("node ci/check.mjs", {"ci/check.mjs": "await $`npm test`;\n"}))
        self.assertTrue(step("node ci/check.mjs", {"ci/check.mjs": 'execSync("npx vitest run", { stdio: "inherit" });\n'}))

    def test_local_actions_are_followed(self):
        action = {".github/actions/check/action.yml": "runs:\n  using: composite\n  steps:\n    - run: npm test\n      shell: bash\n"}
        self.assertTrue(runs_tests(STEP.split("      - run")[0] + "      - uses: ./.github/actions/check\n", files=action))


class CiFormats(unittest.TestCase):
    def test_a_called_workflow_does_not_count_for_its_caller(self):
        called = {".github/workflows/unit.yml": STEP % "          npm test"}
        self.assertFalse(runs_tests("on: push\njobs:\n  a:\n    uses: ./.github/workflows/unit.yml\n", files=called))

    def test_cypress_action_counts_unless_tests_are_turned_off(self):
        base = STEP.split("      - run")[0] + "      - name: UI\n        uses: cypress-io/github-action@v6\n"
        self.assertTrue(runs_tests(base))
        self.assertFalse(runs_tests(base + "        with:\n          runTests: false\n"))
        self.assertTrue(runs_tests(base + "        with:\n          runTests: false\n      - uses: cypress-io/github-action@v6\n"))

    def test_settings_that_look_like_commands_do_not_count(self):
        self.assertFalse(runs_tests("env:\n  command: npm test\n  run: npm test\n" + STEP % "          echo done"))
        base = STEP.split("      - run")[0]
        self.assertFalse(runs_tests(base + "      - run: echo done\n        env:\n          command: npm test\n"))
        self.assertTrue(runs_tests(base + "      - uses: nick-fields/retry@v3\n        with:\n          command: npm test\n"))
        for action in ("./.github/actions/show-message", "acme/show-message@v1"):
            self.assertFalse(runs_tests(base + "      - uses: %s\n        with:\n          command: npm test\n" % action), action)
        self.assertFalse(runs_tests("unit:\n  variables:\n    script: npm test\n  script:\n    - echo\n", ".gitlab-ci.yml"))

    def test_a_comment_after_a_quoted_command(self):
        for line in ('"npm test" # the suite', "'npm test'  # it's the suite", '"npm test"'):
            self.assertTrue(runs_tests(STEP.split("      - run")[0] + "      - run: %s\n" % line), line)
        self.assertFalse(runs_tests(STEP.split("      - run")[0] + '      - run: "npm run build" # npm test\n'))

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
