"""ai-readiness-audit helper: tests kept in the same file as the code, as Rust and in-source Vitest do."""

import re

from .common import ext
from .sourcetext import code_only

RUST_TEST_RE = re.compile(r"^\s*#\[(?:\w+::)*(?:test|rstest|test_case|wasm_bindgen_test|quickcheck)\b")
RUST_TEST_MODULE_RE = re.compile(r"^\s*#\[cfg\((?:all\()?\s*test\b")
VITEST_RE = re.compile(r"^\s*if\s*\(import\.meta\.vitest\)")
RUST_TEST_MACRO_RE = re.compile(r"\b(?:proptest|quickcheck)!")
VITEST_CALL_RE = re.compile(r"\b(?:it|test)\s*[.(]")
RUST_MODULE_BODY_RE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+\w+\s*\{")


def _block_end(lines, start):
    """The last line of the block opened at or after start: the closing brace at the same indent."""
    k = start
    while k < len(lines) - 1 and "{" not in lines[k]:
        k += 1
    if lines[k].count("{") == lines[k].count("}"):
        return k
    indent = re.match(r"\s*", lines[start]).group(0)
    return next((j for j in range(k + 1, len(lines)) if lines[j].startswith(indent + "}")), len(lines) - 1)


def inline_test_lines(path, text):
    """How many lines of a source file are tests. 0 means the file has none."""
    rust = ext(path) == ".rs"
    if not rust and "import.meta.vitest" not in text:
        return 0
    lines, total, i = code_only(path, text).splitlines(), 0, 0
    while i < len(lines):
        start = i
        if rust and (RUST_TEST_RE.match(lines[i]) or RUST_TEST_MODULE_RE.match(lines[i])):
            while start < len(lines) - 1 and re.match(r"^\s*(#\[.*|//.*)?$", lines[start]):
                start += 1
            found = RUST_TEST_RE.match(lines[i]) or RUST_MODULE_BODY_RE.match(lines[start])
        else:
            found = not rust and VITEST_RE.match(lines[i])
        if found:
            end = _block_end(lines, start)
            holds_test = any((RUST_TEST_RE if rust else VITEST_CALL_RE).search(ln) or RUST_TEST_MACRO_RE.search(ln) for ln in lines[i : end + 1])
            total += end - i + 1 if holds_test else 0
            i = end
        i += 1
    return total
