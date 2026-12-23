"""How commands are read out of each CI system's file: what counts as a command, and what only looks like one."""

import unittest

from tests.test_ci_tests_detection import STEP, package, runs_tests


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

    def test_cloud_build_arguments_keep_their_boundaries(self):
        build = "steps:\n- name: %s\n  entrypoint: %s\n  args: [%s]\n"
        self.assertFalse(runs_tests(build % ("x", "echo", "'pytest -q'"), "cloudbuild.yaml"))
        self.assertFalse(runs_tests(build % ("x", "echo", "'a', 'npm test && pytest'"), "cloudbuild.yaml"))
        self.assertTrue(runs_tests(build % ("x", "bash", "'-c', 'npm ci && npm test'"), "cloudbuild.yaml"))
        self.assertTrue(runs_tests(build % ("x", "bash", "'-ceu', 'npm test'"), "cloudbuild.yaml"))
        self.assertTrue(runs_tests("steps:\n- name: gcr.io/cloud-builders/npm\n  args:\n  - test\n", "cloudbuild.yaml"))
        self.assertTrue(runs_tests("steps:\n- name: node:20\n  args: ['npm', 'test']\n", "cloudbuild.yaml"))
        self.assertTrue(runs_tests("steps:\n- name: node:20\n  script: |\n    npm test\n", "cloudbuild.yaml"))

    def test_travis_runs_the_default_command_of_the_language(self):
        node = "language: node_js\n"
        self.assertTrue(runs_tests(node, ".travis.yml", files=package(test="jest")))
        self.assertFalse(runs_tests(node, ".travis.yml", files=package(test="echo no tests specified")))
        self.assertFalse(runs_tests(node + "script: npm run build\n", ".travis.yml", files=package(test="jest")))
        self.assertTrue(runs_tests("language: go\n", ".travis.yml"))
        self.assertFalse(runs_tests("language: minimal\n", ".travis.yml"))

    def test_azure_tasks_count_by_their_inputs(self):
        self.assertFalse(runs_tests("variables:\n  command: test\nsteps:\n- script: echo done\n", "azure-pipelines.yml"))
        self.assertFalse(runs_tests("steps:\n- script: |\n    cat <<EOF\n    command: test\n    EOF\n", "azure-pipelines.yml"))
        task = "steps:\n- task: %s\n  inputs:\n    %s\n- script: echo done\n"
        for name, inputs, expected in (
            ("DotNetCoreCLI@2", "command: 'test'", True),
            ("DotNetCoreCLI@2", "command: build", False),
            ("Docker@2", "command: test", False),
            ("Npm@1", "command: custom\n    customCommand: 'run test:unit'", True),
            ("Npm@1", "command: custom\n    customCommand: run build", False),
            ("Maven@4", "goals: verify", True),
            ("Maven@4", "goals: compile", False),
            ("VSTest@2", "platform: x64", True),
        ):
            self.assertEqual(runs_tests(task % (name, inputs), "azure-pipelines.yml"), expected, (name, inputs))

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
