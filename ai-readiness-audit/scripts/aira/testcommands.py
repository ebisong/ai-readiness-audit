"""ai-readiness-audit helper: what counts as a test command, an install, or something else."""

import os
import re

from .cicommands import MAX_LINE
from .packages import NAME_OPTIONS, PATH_OPTIONS

# A name such as test, test:unit, e2e-test, testDebugUnitTest or --target=test.
TEST_NAME_RE = re.compile(r"(?:^|[:\-_./=,])tests?(?=$|[:\-_./=,*A-Z])")
# An option's value can't start like an option. Without that, long lists of options take exponential time.
OPTIONS = r"(?:\s+[-+]\S+(?:\s+[^\s\-+]\S*)?)*?"
# Test tools as they appear where a command starts.
RUNNER = (
    r"(?:\S*/)?(?:"
    r"(?:pytest|py\.test|unittest|jest|vitest|mocha|ava|jasmine|rspec|phpunit|pest|tox|nox|gotestsum|ctest|bats)(?:\.(?:js|phar|cmd))?"
    r"|(?:playwright|vp|react-scripts|artisan|manage\.py|bin/rails|fastlane|zig|lein|stack|cabal|forge|hardhat|pants|dart)\s+test"
    r"|cypress\s+run|karma\s+start|ng\s+(?:test|e2e)|cargo\s+(?:t|nextest|tarpaulin|(?:hack|llvm-cov|careful)\s.*\btest)|node\s(?:\S+\s+)*?--test"
    r"|(?:go|cargo|dotnet|deno|bun|swift|mix|rails|flutter|bazel|bazelisk)" + OPTIONS + r"\s+test"
    r"|sbt\s(?:.*[\s_;/])?test(?:Only|Quick)?|xcodebuild\s(?:\S+\s+)*?test(?:-without-building)?"
    r")(?=\s|$)"
)
STARTS_WITH_RUNNER_RE = re.compile(r"^" + RUNNER)
HAS_RUNNER_RE = re.compile(r"(?:^|\s)" + RUNNER)
JVM_RE = re.compile(r"^(?:\S*/)?(mvnw?|gradlew?)(?:\.(?:cmd|bat))?$")
JVM_TASK_RE = re.compile(r"^(?:\S*:)?(?:test\w*|\w*Test|check|verify|connected\w*|build|package|install|deploy)$")
JVM_SKIP_RE = re.compile(r"-DskipTests(?!=false)|-Dmaven\.test\.skip(?!=false)|(?:-x|--exclude-task)\s+\S*test", re.I)

PACKAGE_MANAGERS = {"npm", "pnpm", "yarn", "bun"}
TASK_RUNNERS = {"turbo", "nx", "rake", "composer", "lerna", "moon", "task", "mise", "hatch", "pdm", "deno", "invoke", "inv", "run-s", "run-p", "npm-run-all"}
MAKE = {"make", "gmake", "just"}
INSTALLERS = PACKAGE_MANAGERS | set("pip pip3 uv poetry pipx pdm conda mamba apt apt-get apk yum dnf brew choco gem bundle composer go cargo dotnet".split())
INSTALL_VERBS = {"install", "add", "i"}
# Words that come before the command that really runs.
PREFIXES = {"sudo", "then", "do", "else", "elif", "if", "while", "!", "{", "time", "exec", "env", "nohup", "npx", "bunx", "cross-env", "xvfb-run"}
# Tools that run the command given somewhere in their arguments.
WRAPPERS = set(
    "docker docker-compose podman coverage nyc c8 dotenv timeout nice retry doppler op infisical nix nix-shell devbox conda mamba micromamba "
    "start-server-and-test percy hatch pdm rye poe direnv mise asdf bundle wait-on firebase script strace".split()
)
# Options of npx, uv run and similar that take a value.
PREFIX_VALUE_OPTIONS = {"-p", "--package", "--extra", "--group", "--with", "--python"}
RUN_PREFIXES = {
    ("bun", "x"),
    ("yarn", "dlx"),
    ("bundle", "exec"),
    ("uv", "run"),
    ("poetry", "run"),
    ("pipenv", "run"),
    ("pnpm", "exec"),
    ("yarn", "exec"),
    ("npm", "exec"),
    ("pnpm", "dlx"),
}
# Commands that print, move files or check something other than behaviour. Naming a test tool in them runs nothing.
OTHER_COMMANDS = set(
    "echo printf exit true false : cat ls rm cp mv mkdir cd export set source . grep sed awk find git gh curl wget chmod touch tar zip which type "
    "command hash test [ [[ eslint prettier tsc vue-tsc biome oxlint stylelint ruff mypy black flake8 pyright pylint shellcheck".split()
)
# Options and subcommands that list, compile or describe tests without running them.
NO_RUN_FLAGS = {"--no-run", "--collect-only", "--co", "--listTests", "--list", "--list-tests", "--dry-run", "--show-only"}
NO_RUN_BY_TOOL = {
    "go": ({"-c", "-list"}, set()),
    "ctest": ({"-N"}, set()),
    "vitest": (set(), {"list"}),
    "cargo": (set(), {"list", "archive"}),
    "swift": (set(), {"list"}),
}
SHELLS = {"bash", "sh", "zsh"}
INTERPRETERS = {"python", "node", "tsx", "ts-node", "ruby", "php", "perl"}
CODE_FILE_RE = re.compile(r"\.(sh|bash|py|[cm]?[jt]s|rb|php|pl)$")


def program_words(words):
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
            words = words[2:] if words[0] in PREFIX_VALUE_OPTIONS else words[1:]
    return words


def is_install(words):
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


def program_name(words):
    """python for .venv/bin/python3.12"""
    return re.sub(r"(?<=[a-z])[\d.]+$", "", os.path.basename(words[0]))


def runs_no_tests(words):
    """Whether the command only lists, compiles or describes tests, as in cargo test --no-run or vitest list."""
    if not words:
        return False
    flags, subcommands = NO_RUN_BY_TOOL.get(program_name(words), (set(), set()))
    return bool(NO_RUN_FLAGS & set(words) or flags & set(words) or subcommands & set(words[1:3]) or words[-1] in ("--help", "--version"))


def starts_test_runner(words):
    """Whether a test tool stands where a command starts, not only among the arguments of another program."""
    name = program_name(words)
    # A quoted argument is one word, so its spaces can't look like a command.
    plain = [re.sub(r"\s", "_", w) for w in words]
    if name in SHELLS | INTERPRETERS or CODE_FILE_RE.search(words[0]):
        # What follows the script's own name are arguments for the script.
        script = next((i for i, w in enumerate(words) if CODE_FILE_RE.search(w)), len(words))
        end = script + (2 if words[script : script + 1] and words[script].endswith("manage.py") else 1)
        return bool(HAS_RUNNER_RE.search(" ".join(plain[:end])[:MAX_LINE]))
    if name in WRAPPERS:
        return bool(HAS_RUNNER_RE.search(" ".join(plain)[:MAX_LINE]))
    module = plain[plain.index("-m") + 1 :] if "-m" in plain else []
    return any(STARTS_WITH_RUNNER_RE.search(" ".join(p)[:MAX_LINE]) for p in (plain, module))
