"""ai-readiness-audit helper: common."""

import os
import re
import subprocess

VERSION = "4.2.0"


SKIP_DIRS = {
    ".git",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "out",
    "target",
    ".next",
    ".nuxt",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "coverage",
    ".cache",
    ".turbo",
    "bower_components",
    "Pods",
    ".gradle",
    "bin/Debug",
    "site-packages",
    ".idea",
    ".svelte-kit",
    "tmp",
}


CODE_EXT = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".vue",
    ".svelte",
    ".py",
    ".rb",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".php",
    ".cs",
    ".scala",
    ".ex",
    ".exs",
    ".dart",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".m",
    ".mm",
    ".sql",
    ".sh",
    ".clj",
    ".lua",
    ".r",
}


MAX_READ_BYTES = 1_000_000


TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs|e2e|cypress|playwright|testing)(/|$)"
    r"|(^|/)(test_[^/]+|[^/]+_test|[^/]+\.(test|spec)|[^/]+_spec)\.[a-z]+$"
    r"|(^|/)conftest\.py$",
    re.IGNORECASE,
)


NON_PRODUCT_RE = re.compile(
    r"(^|/)(examples?|samples?|demos?|docs?|fixtures?|benchmarks?|scripts|website|site)/",
    re.IGNORECASE,
)


NON_PRODUCT_KEEP_SCRIPTS_RE = re.compile(
    r"(^|/)(examples?|samples?|demos?|docs?|fixtures?|benchmarks?|website|site)/",
    re.IGNORECASE,
)


SOURCE_ROOT_RE = re.compile(r"^(src|lib|app|apps|pkg|cmd|internal|packages)/")


def product_filter(src_files, sizes):
    """Regex for non-product paths. scripts/ is product when it holds most of the code and there is no
    conventional source root (for example a tool or skill repo that ships its code in scripts/)."""
    total = sum(sizes.get(f, 0) for f in src_files)
    in_scripts = sum(sizes.get(f, 0) for f in src_files if re.search(r"(^|/)scripts/", f) and not NON_PRODUCT_KEEP_SCRIPTS_RE.search(f))
    if total and in_scripts * 2 > total and not any(SOURCE_ROOT_RE.match(f) for f in src_files):
        return NON_PRODUCT_KEEP_SCRIPTS_RE
    return NON_PRODUCT_RE


GENERATED_RE = re.compile(
    r"(^|/)(dist|build|vendor|node_modules)/|\.min\.(js|css)$|\.pb\.go$|"
    r"_pb2\.py$|\.generated\.|\.g\.dart$|\.d\.ts$",
    re.IGNORECASE,
)


def run_git(repo, args, timeout=60):
    try:
        p = subprocess.run(
            ["git", "-C", repo, "-c", "core.quotepath=off"] + args,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        if p.returncode != 0:
            return None
        return p.stdout
    except Exception:
        return None


def list_files(repo):
    out = run_git(repo, ["ls-files", "-z"])
    if out is not None:
        files = [f for f in out.split("\0") if f]
        # also include untracked-but-not-ignored files (e.g. a new CLAUDE.md)
        extra = run_git(repo, ["ls-files", "-z", "--others", "--exclude-standard"])
        if extra:
            files += [f for f in extra.split("\0") if f and f not in files]
        return sorted(set(files)), "git"
    files = []
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            files.append(os.path.relpath(os.path.join(root, n), repo))
    return sorted(files), "walk"


def is_skipped(path):
    parts = path.split("/")
    return any(p in SKIP_DIRS for p in parts[:-1])


def read_text(repo, path):
    full = os.path.join(repo, path)
    try:
        if os.path.islink(full) or os.path.getsize(full) > MAX_READ_BYTES:
            return None
        with open(full, "rb") as fh:
            data = fh.read()
        if b"\0" in data[:8000]:
            return None
        return data.decode("utf-8", errors="replace")
    except Exception:
        return None


def line_count(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def ext(path):
    base = os.path.basename(path)
    _, e = os.path.splitext(base)
    return e.lower()


def is_test(path):
    return bool(TEST_PATH_RE.search(path)) and ext(path) in CODE_EXT | {".feature"}


# ---------------------------------------------------------------- main
def repo_identity(repo):
    """owner/name from the origin remote (credentials and host dropped), else the folder name."""
    url = (run_git(repo, ["remote", "get-url", "origin"]) or "").strip()
    m = re.search(r"[:/]([^/:@]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else os.path.basename(os.path.abspath(repo))
