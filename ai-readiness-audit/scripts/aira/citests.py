"""ai-readiness-audit helper: which CI files run tests, decided from the commands they run (docs/adr/0003)."""

import os
import re

from .cicommands import MAX_LINE, ci_commands
from .ciparse import load_package_scripts, makefile_prerequisites, makefile_recipes
from .citrace import PM_SKIP
from .common import read_text
from .shell import split_commands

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
VALUE_OPTIONS = {"--filter", "-F", "--prefix", "-C", "--cwd", "--dir", "-w", "--workspace", "workspace"}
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
STRING_RE = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'")
PRINT_RE = re.compile(r"^\s*(#|//|\*)|\b(print|puts|console\.\w+|log\w*(\.\w+)?|die|exit)\s*\(")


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
            elif w in VALUE_OPTIONS or w == "-m":
                skip = True
            elif not w.startswith("-"):
                return False
    return False


class _Tracer:
    """Follows the commands of one CI file into package scripts, make targets and repository files."""

    def __init__(self, repo, files, fset, context):
        self.repo, self.files, self.fset = repo, files, fset
        self.scripts, self.recipes, self.prerequisites = context
        self.seen = set()
        self.depth = 0
        self.checked = 0

    def runs_tests(self, text):
        return any(self._command_runs_tests(words) for words in split_commands(text))

    def _named_test_runs(self, text):
        """Something named "test" counts unless all it does is print, install, lint or call scripts that run no tests."""
        for words in split_commands(text):
            if self._command_runs_tests(words):
                return True
            program = _program(words)
            if program and program[0] not in OTHER_COMMANDS | PACKAGE_MANAGERS | MAKE and not _is_install(program):
                return True
        return False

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
            return any(self._make_target(w) for w in rest if not w.startswith("-") and "=" not in w)
        if name in TASK_RUNNERS and any(TEST_NAME_RE.search(w) for w in rest):
            return True
        if name in ("docker", "docker-compose", "podman") and ("run" in rest or "exec" in rest):
            # The command inside the container follows the image or service name.
            start = next((i for i, w in enumerate(rest) if w in PACKAGE_MANAGERS | MAKE | SHELLS), None)
            return start is not None and self._command_runs_tests(rest[start:])
        return any(self._file(w) for w in words[:1] + (rest if name in SHELLS | INTERPRETERS else [])[:4])

    def _package_script(self, manager, rest):
        words, skip = [], False
        for w in rest:
            if skip or w in VALUE_OPTIONS:
                skip = not skip
            elif not w.startswith("-"):
                words.append("test" if w in ("t", "tst") else w)
        explicit = [w for w in words if w in ("run", "run-script")]
        words = words[words.index(explicit[0]) + 1 :] if explicit else words
        # Without "run", npm accepts only a few script names, and "ci" or "install" is never a script.
        if not words or not explicit and (words[0] in PM_SKIP or manager == "npm" and words[0] != "test"):
            return False
        name = words[0]
        bodies = sorted((d, body) for (d, key), body in self.scripts.items() if key == name)
        if bodies:
            # The folder isn't always known, so any package's script with this name can count.
            return any(self._visit(("script", d, name)) and self._body_runs_tests(name, body) for d, body in bodies)
        return bool(TEST_NAME_RE.search(name)) or self._file(name)

    def _check_make_target(self, target):
        if target not in self.recipes:
            return bool(TEST_NAME_RE.search(target))
        if not self._visit(("make", target)):
            return False
        # $(GO) test is "go test"; @, - and + in front of a line are make's own marks.
        body = re.sub(r"\$[({](\w+)[)}]", lambda m: m.group(1).lower(), self.recipes[target])
        body = re.sub(r"(?m)^\s*[@\-+]+", "", body)
        needs = self.prerequisites.get(target, [])
        if not body.strip() and not needs:
            return bool(TEST_NAME_RE.search(target))
        return self._body_runs_tests(target, body) or any(self._make_target(t) for t in needs if t in self.recipes)

    def _file(self, word):
        path = os.path.normpath(word)
        if not CODE_FILE_RE.search(path):
            return False
        found = [path] if path in self.fset else [f for f in self.files if f.endswith("/" + path)]
        if not found:
            return bool(TEST_NAME_RE.search(path))
        return any(self._visit(("file", f)) and self._file_runs_tests(f) for f in found)

    def _file_runs_tests(self, path):
        text = read_text(self.repo, path) or ""
        if path.endswith((".sh", ".bash")):
            return self._body_runs_tests(path, text)
        if TEST_NAME_RE.search(path):
            return True
        # In other languages a command is a string, or a list of strings on one line.
        lines = [ln for ln in text.splitlines() if len(ln) <= MAX_LINE and not PRINT_RE.search(ln)]
        return any(self.runs_tests(" ".join(a or b for a, b in STRING_RE.findall(ln))) for ln in lines)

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
    for folder in re.findall(r"(?m)^\s*(?:-\s+)?uses\s*:\s*['\"]?(\./[^'\"\s#]+)", text):
        for path in (os.path.normpath(folder) + "/action.yml", os.path.normpath(folder) + "/action.yaml"):
            if path in fset and any(tracer.runs_tests(c) for c in ci_commands(".github/action", read_text(repo, path) or "")):
                return True
    return False


def ci_files_running_tests(repo, files, fset, ci_files):
    context = (load_package_scripts(repo, files), makefile_recipes(repo, fset), makefile_prerequisites(repo, fset))
    out = []
    for f in ci_files:
        text = read_text(repo, f) or ""
        tracer = _Tracer(repo, files, fset, context)
        runs = any(tracer.runs_tests(c) for c in ci_commands(f, text))
        if f.startswith(".github/"):
            runs = runs or _github_action_runs_tests(tracer, repo, fset, text)
        elif f == ".travis.yml":
            # Travis runs the language's default test command when a file sets no script.
            runs = runs or ("language:" in text and not re.search(r"(?m)^\s*(-\s+)?script\s*:", text))
        elif f == "azure-pipelines.yml":
            runs = runs or bool(re.search(r"(?m)^\s*command\s*:\s*['\"]?test['\"]?\s*$|^\s*-\s+task\s*:\s*VSTest@", text))
        if runs:
            out.append(f)
    return out
