"""ai-readiness-audit helper: which CI files run tests, decided from the commands they run (docs/adr/0003)."""

import os
import re

from .cicommands import MAX_LINE, ci_commands
from .ciparse import makefile_prerequisites, makefile_recipes
from .common import read_text
from .packages import NAME_OPTIONS, PATH_OPTIONS, Packages
from .shell import split_commands
from .sourcetext import executed_commands, only_prints

# A name such as test, test:unit, e2e-test, testDebugUnitTest or --target=test.
TEST_NAME_RE = re.compile(r"(?:^|[:\-_./=,])tests?(?=$|[:\-_./=,*A-Z])")
# An option's value can't start like an option. Without that, long lists of options take exponential time.
OPTIONS = r"(?:\s+[-+]\S+(?:\s+[^\s\-+]\S*)?)*?"
RUNNER_RE = re.compile(
    r"(?:^|\s)(?:"
    r"(?:\S*/)?(?:pytest|py\.test|unittest|jest|vitest|mocha|ava|jasmine|rspec|phpunit|pest|tox|nox|gotestsum|ctest|bats|nextest)(?:\.(?:js|phar|cmd))?"
    r"|(?:playwright|vp|react-scripts|artisan|manage\.py|bin/rails|fastlane|zig|lein|stack|cabal|forge|hardhat|pants|dart)\s+test"
    r"|cypress\s+run|karma\s+start|ng\s+(?:test|e2e)|cargo\s+t|node\s(?:\S+\s+)*?--test"
    r"|(?:go|cargo|dotnet|deno|bun|swift|mix|rails|flutter|bazel|bazelisk)" + OPTIONS + r"\s+test"
    r"|sbt\s(?:.*[\s_;/])?test(?:Only|Quick)?|xcodebuild\s(?:\S+\s+)*?test(?:-without-building)?"
    r")(?=\s|$)"
)
JVM_RE = re.compile(r"^(?:\S*/)?(mvnw?|gradlew?)(?:\.(?:cmd|bat))?$")
JVM_TASK_RE = re.compile(r"^(?:\S*:)?(?:test\w*|\w*Test|check|verify|connected\w*|build|package|install|deploy)$")
JVM_SKIP_RE = re.compile(r"-DskipTests(?!=false)|-Dmaven\.test\.skip(?!=false)|(?:-x|--exclude-task)\s+\S*test", re.I)

PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "bun"}
TASK_RUNNERS = {"turbo", "nx", "rake", "composer", "lerna", "moon", "task", "mise", "hatch", "pdm", "deno", "invoke", "inv", "run-s", "run-p", "npm-run-all"}
MAKE = {"make", "gmake", "just"}
INSTALLERS = PACKAGE_MANAGERS | set("pip pip3 uv poetry pipx pdm conda mamba apt apt-get apk yum dnf brew choco gem bundle composer go cargo dotnet".split())
# Real CI setups nest a few levels. The limit keeps an odd file from exhausting the stack.
MAX_DEPTH = 40
MAX_COMMANDS = 5000
MAX_CYPRESS_STEPS = 50
INSTALL_VERBS = {"install", "add", "i"}
# Words that come before the command that really runs.
PREFIXES = {"sudo", "then", "do", "else", "elif", "if", "while", "!", "{", "time", "exec", "env", "nohup", "npx", "bunx", "cross-env", "xvfb-run"}
RUN_PREFIXES = {("uv", "run"), ("poetry", "run"), ("pipenv", "run"), ("pnpm", "exec"), ("yarn", "exec"), ("npm", "exec"), ("pnpm", "dlx")}
# Commands that print, move files or check something other than behaviour. Naming a test tool in them runs nothing.
OTHER_COMMANDS = set(
    "echo printf exit true false : cat ls rm cp mv mkdir cd export set source . grep sed awk find git gh curl wget chmod touch tar zip which type "
    "command hash test [ [[ eslint prettier tsc vue-tsc biome oxlint stylelint ruff mypy black flake8 pyright pylint shellcheck".split()
)
SHELLS = {"bash", "sh", "zsh"}
INTERPRETERS = {"python", "python3", "node", "tsx", "ts-node", "ruby", "php", "perl"}
CODE_FILE_RE = re.compile(r"\.(sh|bash|py|[cm]?[jt]s|rb|php|pl)$")


def _program(words):
    """The command without what comes before it: variables, sudo, npx, uv run and so on."""
    words = list(words)
    while words:
        if tuple(words[:2]) in RUN_PREFIXES:
            words = words[2:]
        elif words[0] in PREFIXES or re.match(r"^\w+=", words[0]):
            words = words[1:]
        else:
            break
        while words and words[0].startswith("-") and words[0] != "-c":
            words = words[1:]
    return words


def _is_install(words):
    if words[0] in INSTALLERS or words[1:3] == ["-m", "pip"]:
        skip = False
        for w in words[1:]:
            if w in INSTALL_VERBS:
                return True
            if skip or w in ("pip", "tool", "global"):
                skip = False
            elif w in PATH_OPTIONS | NAME_OPTIONS or w == "-m":
                skip = True
            elif not w.startswith("-"):
                return False
    return False


class _Tracer:
    """Follows the commands of one CI file into package scripts, make targets and repository files."""

    def __init__(self, repo, files, fset, context):
        self.repo, self.files, self.fset = repo, files, fset
        self.packages, self.recipes, self.prerequisites = context
        self.folders = {""}
        for f in files:
            folder = os.path.dirname(f)
            while folder and folder not in self.folders:
                self.folders.add(folder)
                folder = os.path.dirname(folder)
        # The folder the next command runs in. None means it can't be told.
        self.cwd = ""
        self.seen = set()
        self.depth = 0
        self.checked = 0

    def _any_command(self, text, check):
        """Whether check is true for any command in the text, following each "cd" along the way."""
        before = self.cwd
        try:
            for words in split_commands(text):
                program = _program(words)
                if program and program[0] in ("cd", "pushd"):
                    self.cwd = self._folder(program[1] if len(program) > 1 else "-")
                elif check(words):
                    return True
            return False
        finally:
            self.cwd = before

    def _folder(self, target):
        path = os.path.normpath(os.path.join(self.cwd or "", target))
        path = "" if path == "." else path
        return path if self.cwd is not None and path in self.folders else None

    def runs_tests(self, text):
        return self._any_command(text, self._command_runs_tests)

    def _named_test_runs(self, text):
        """Something named "test" counts unless all it does is print, install, lint or call scripts that run no tests."""
        return self._any_command(text, self._may_run_tests)

    def _may_run_tests(self, words):
        if self._command_runs_tests(words):
            return True
        program = _program(words)
        if not program or program[0] in OTHER_COMMANDS | PACKAGE_MANAGERS | MAKE or _is_install(program):
            return False
        files = [f for w in self._file_words(program) for f in self._find(w)]
        return any(self._visit(("named", f)) and self._named_file_runs(f) for f in files) if files else True

    def _named_file_runs(self, path):
        text = read_text(self.repo, path) or ""
        return self._named_test_runs(text) if path.endswith((".sh", ".bash")) else not only_prints(path, text)

    def _body_runs_tests(self, name, text):
        return self._named_test_runs(text) if TEST_NAME_RE.search(name) else self.runs_tests(text)

    def _nested(self, check, value):
        self.checked += 1
        if self.depth >= MAX_DEPTH or self.checked > MAX_COMMANDS:
            return False
        self.depth += 1
        try:
            return check(value)
        finally:
            self.depth -= 1

    def _command_runs_tests(self, words):
        return self._nested(self._check_command, words)

    def _make_target(self, target):
        return self._nested(self._check_make_target, target)

    def _check_command(self, words):
        words = _program(words)
        if not words or words[0] in OTHER_COMMANDS or _is_install(words):
            return False
        name, rest = os.path.basename(words[0]), words[1:]
        if name in SHELLS and "-c" in rest[:-1]:
            return self.runs_tests(rest[rest.index("-c") + 1])
        if name == "concurrently":
            return any(self.runs_tests(re.sub(r"^npm:", "npm run ", w)) for w in rest if not w.startswith("-"))
        if JVM_RE.match(words[0]):
            return any(JVM_TASK_RE.match(w) for w in rest) and not JVM_SKIP_RE.search(" ".join(rest))
        # A quoted argument is one word, so its spaces can't look like a command.
        if RUNNER_RE.search(" ".join(re.sub(r"\s", "_", w) for w in words)[:MAX_LINE]):
            return True
        # "wrapper -- command" runs the command, whether the wrapper is a tool or a package script.
        wrapped = rest[rest.index("--") + 1 :] if "--" in rest else []
        rest = rest[: rest.index("--")] if wrapped else rest
        if wrapped and self._command_runs_tests(wrapped):
            return True
        if name in PACKAGE_MANAGERS:
            return self._package_script(name, rest)
        if name in MAKE:
            targets = [w for i, w in enumerate(rest) if not w.startswith("-") and "=" not in w and rest[i - 1 : i] != ["-C"]]
            return any(TEST_NAME_RE.search(w) if "-C" in rest else self._make_target(w) for w in targets)
        if name in TASK_RUNNERS and any(TEST_NAME_RE.search(w) for w in rest):
            return True
        if name in ("docker", "docker-compose", "podman") and ("run" in rest or "exec" in rest):
            # The command inside the container follows the image or service name.
            start = next((i for i, w in enumerate(rest) if w in PACKAGE_MANAGERS | MAKE | SHELLS), None)
            before, self.cwd = self.cwd, None
            try:
                return start is not None and self._command_runs_tests(rest[start:])
            finally:
                self.cwd = before
        return any(self._file(w) for w in self._file_words(words))

    def _file_words(self, words):
        runs_files = os.path.basename(words[0]) in SHELLS | INTERPRETERS
        return [w for w in words[:1] + (words[1:5] if runs_files else []) if CODE_FILE_RE.search(w)]

    def _package_script(self, manager, rest):
        name, bodies = self.packages.resolve(manager, rest, self.cwd)
        if not bodies:
            return bool(name) and (bool(TEST_NAME_RE.search(name)) or self._file(name))
        before = self.cwd
        for folder, body in bodies:
            self.cwd = folder
            try:
                if self._visit(("script", folder, name)) and self._body_runs_tests(name, body):
                    return True
            finally:
                self.cwd = before
        return False

    def _check_make_target(self, target):
        # Only the Makefile at the top of the repository is read.
        if target not in self.recipes or self.cwd:
            return bool(TEST_NAME_RE.search(target))
        if not self._visit(("make", target)):
            return False
        # $(GO) test is "go test"; @, - and + in front of a line are make's own marks.
        body = re.sub(r"\$[({](\w+)[)}]", lambda m: m.group(1).lower(), self.recipes[target])
        body = re.sub(r"(?m)^[ \t]*[@\-+]+", "", body)
        needs = self.prerequisites.get(target, [])
        if not body.strip() and not needs:
            return bool(TEST_NAME_RE.search(target))
        return self._body_runs_tests(target, body) or any(self._make_target(t) for t in needs if t in self.recipes)

    def _find(self, word):
        """The repository files a path can mean: from the current folder, from the top, or by its ending."""
        for path in (os.path.normpath(os.path.join(self.cwd or "", word)), os.path.normpath(word)):
            if path in self.fset:
                return [path]
        return [f for f in self.files if f.endswith("/" + path)]

    def _file(self, word):
        if not CODE_FILE_RE.search(word):
            return False
        found = self._find(word)
        if not found:
            return bool(TEST_NAME_RE.search(word))
        return any(self._visit(("file", f, self.cwd)) and self._file_runs_tests(f) for f in found)

    def _file_runs_tests(self, path):
        text = read_text(self.repo, path) or ""
        if path.endswith((".sh", ".bash")):
            return self._body_runs_tests(path, text)
        if TEST_NAME_RE.search(path):
            return not only_prints(path, text)
        return any(self.runs_tests(c) for c in executed_commands(path, text))

    def _visit(self, key):
        new = key not in self.seen
        self.seen.add(key)
        return new


def _cypress_steps(text):
    """Each step that uses the Cypress action, as text."""
    lines = text.splitlines()
    uses = [i for i, ln in enumerate(lines) if re.match(r"^\s*(?:-\s+)?uses\s*:\s*['\"]?cypress-io/github-action", ln)]
    for i in uses[:MAX_CYPRESS_STEPS]:
        line = lines[i]
        start = i
        while start and not (re.match(r"^\s*-\s", lines[start]) and lines[start].index("-") < line.index("uses")):
            start -= 1
        dash, end = lines[start].find("-"), start + 1
        while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > dash):
            end += 1
        yield "\n".join(lines[start:end])


def _github_action_runs_tests(tracer, repo, fset, text):
    if any(not re.search(r"runTests\s*:\s*['\"]?false", step) for step in _cypress_steps(text)):
        return True
    for folder in re.findall(r"(?m)^[ \t]*(?:-\s+)?uses\s*:\s*['\"]?(\./[^'\"\s#]+)", text):
        for path in (os.path.normpath(folder) + "/action.yml", os.path.normpath(folder) + "/action.yaml"):
            if path in fset and any(tracer.runs_tests(c) for c in ci_commands(".github/action", read_text(repo, path) or "")):
                return True
    return False


def ci_files_running_tests(repo, files, fset, ci_files):
    context = (Packages(repo, files), makefile_recipes(repo, fset), makefile_prerequisites(repo, fset))
    out = []
    for f in ci_files:
        text = read_text(repo, f) or ""
        tracer = _Tracer(repo, files, fset, context)
        runs = any(tracer.runs_tests(c) for c in ci_commands(f, text))
        if f.startswith(".github/"):
            runs = runs or _github_action_runs_tests(tracer, repo, fset, text)
        elif f == ".travis.yml":
            # Travis runs the language's default test command when a file sets no script.
            runs = runs or ("language:" in text and not re.search(r"(?m)^[ \t]*(-\s+)?script\s*:", text))
        elif f == "azure-pipelines.yml":
            runs = runs or bool(re.search(r"(?m)^[ \t]*command\s*:\s*['\"]?test['\"]?\s*$|^[ \t]*-\s+task\s*:\s*VSTest@", text))
        if runs:
            out.append(f)
    return out
