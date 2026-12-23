"""ai-readiness-audit helper: which CI files run tests, decided from the commands they run (docs/adr/0003)."""

import os
import re

from .cicommands import ci_commands
from .ciparse import makefile_default, makefile_prerequisites, makefile_recipes
from .common import read_text
from .packages import Packages
from .shell import split_commands
from .sourcetext import executed_commands, only_prints
from .testcommands import (
    CODE_FILE_RE,
    INTERPRETERS,
    JVM_RE,
    JVM_SKIP_RE,
    JVM_TASK_RE,
    MAKE,
    OTHER_COMMANDS,
    PACKAGE_MANAGERS,
    SHELLS,
    TASK_RUNNERS,
    TEST_NAME_RE,
    WRAPPERS,
    is_install,
    program_name,
    program_words,
    runs_no_tests,
    starts_test_runner,
)

# Real CI setups nest a few levels. The limit keeps an odd file from exhausting the stack.
MAX_DEPTH = 40
MAX_COMMANDS = 5000
MAX_CYPRESS_STEPS = 50


class _Tracer:
    """Follows the commands of one CI file into package scripts, make targets and repository files."""

    def __init__(self, repo, files, fset, context):
        self.repo, self.files, self.fset = repo, files, fset
        self.packages, self.recipes, self.prerequisites, self.default_target = context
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
                program = program_words(words)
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
        program = program_words(words)
        if not program or program[0] in OTHER_COMMANDS | PACKAGE_MANAGERS | MAKE or is_install(program) or runs_no_tests(program):
            return False
        path, code = self._inline_code(program)
        if code is not None:
            return not only_prints(path, code)
        files = [f for w in self._file_words(program) for f in self._find(w)]
        return any(self._visit(("named", f)) and self._nested(self._named_file_runs, f) for f in files) if files else True

    def _inline_code(self, words):
        """The code in node -e "..." or python -c "...", with a file name that gives its language."""
        name = program_name(words)
        flags = [i for i, w in enumerate(words[:-1]) if w in ("-e", "-c", "--eval", "-r")] if name in INTERPRETERS else []
        if not flags or name == "node" and words[flags[0]] in ("-c", "-r") or name != "php" and words[flags[0]] == "-r":
            return "", None
        return {"python": "x.py", "ruby": "x.rb", "php": "x.php", "perl": "x.pl"}.get(name, "x.js"), words[flags[0] + 1]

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
        words = program_words(words)
        if not words or words[0] in OTHER_COMMANDS or is_install(words) or runs_no_tests(words):
            return False
        name, rest = program_name(words), words[1:]
        # bash -c "...", also as -lc or -ceu
        flag = next((i for i, w in enumerate(rest[:-1]) if re.match(r"^-[abd-z]*c[a-z]*$", w)), None) if name in SHELLS else None
        if flag is not None:
            return self.runs_tests(rest[flag + 1])
        if name == "concurrently":
            return any(self.runs_tests(re.sub(r"^npm:", "npm run ", w)) for w in rest if not w.startswith("-"))
        if JVM_RE.match(words[0]):
            return any(JVM_TASK_RE.match(w) for w in rest) and not JVM_SKIP_RE.search(" ".join(rest))
        if starts_test_runner(words):
            return True
        path, code = self._inline_code(words)
        if code is not None:
            return any(self.runs_tests(c) for c in executed_commands(path, code))
        # "wrapper -- command" runs the command, whether the wrapper is a tool or a package script.
        # After a script or an interpreter, "--" only starts the script's own arguments.
        runs_script = name in SHELLS | INTERPRETERS or CODE_FILE_RE.search(words[0])
        wrapped = rest[rest.index("--") + 1 :] if "--" in rest and not runs_script else []
        rest = rest[: rest.index("--")] if wrapped else rest
        if wrapped and self._command_runs_tests(wrapped):
            return True
        if name in PACKAGE_MANAGERS:
            return self._package_script(name, rest)
        if name in MAKE:
            targets = [w for i, w in enumerate(rest) if not w.startswith("-") and "=" not in w and rest[i - 1 : i] not in (["-C"], ["-j"])]
            if not targets:
                # Only the Makefile at the top is read, so the default of another folder is unknown.
                return self.cwd == "" and "-C" not in rest and self._make_target(self.default_target)
            return any(TEST_NAME_RE.search(w) if "-C" in rest else self._make_target(w) for w in targets)
        if name in TASK_RUNNERS and any(TEST_NAME_RE.search(w) for w in rest):
            return True
        if name in WRAPPERS and any(self.runs_tests(w) for w in rest if re.search(r"\s", w)):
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
        runs_files = program_name(words) in SHELLS | INTERPRETERS
        return [w for w in words[:1] + (words[1:5] if runs_files else []) if CODE_FILE_RE.search(w)]

    def _package_script(self, manager, rest):
        words, bodies, known = self.packages.resolve(manager, rest, self.cwd)
        name = words[0] if words else ""
        if not bodies:
            # A package manager also runs installed tools by name, as in yarn jest.
            return bool(name) and (starts_test_runner(words) or not known and bool(TEST_NAME_RE.search(name)) or self._file(name))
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
    context = (Packages(repo, files), makefile_recipes(repo, fset), makefile_prerequisites(repo, fset), makefile_default(repo, fset))
    out = []
    for f in ci_files:
        text = read_text(repo, f) or ""
        tracer = _Tracer(repo, files, fset, context)
        runs = any(tracer.runs_tests(c) for c in ci_commands(f, text))
        if f.startswith(".github/"):
            runs = runs or _github_action_runs_tests(tracer, repo, fset, text)
        if runs:
            out.append(f)
    return out
