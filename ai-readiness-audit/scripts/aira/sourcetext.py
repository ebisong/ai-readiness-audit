"""ai-readiness-audit helper: tell code from comments and strings, and find the commands that code runs."""

import re

from .common import ext

# Every pattern also matches an unclosed string or comment, so hostile text is read once, never rescanned.
_QUOTED = r"\"(?:[^\"\\\n]|\\.)*\"?|'(?:[^'\\\n]|\\.)*'?"
_BACKTICK = r"`(?:[^`\\]|\\.)*`?"
_SLASH_COMMENTS = r"//[^\n]*|/\*(?:.*?\*/|.*)"
_HASH_COMMENT = r"#[^\n]*"
_COMMENTS = {".py": _HASH_COMMENT, ".rb": _HASH_COMMENT, ".pl": _HASH_COMMENT, ".php": _SLASH_COMMENTS + "|" + _HASH_COMMENT}
_STRINGS = {
    ".py": r"\"\"\"(?:.*?\"\"\"|.*)|'''(?:.*?'''|.*)|" + _QUOTED,
    ".rs": r"\br(#*)\"(?:.*?\"\1|.*)|\"(?:[^\"\\]|\\.)*\"?|'(?:\\[^'\n]*|[^'\\\n])'",
}
EXEC_CALL = r"\b(?:run|call|check_call|check_output|getoutput|Popen|system|shell_exec|passthru|execa?\w*|spawn\w*|sh)\s*\("
TEST_API_RE = re.compile(r"\bpytest\.main\s*\(|\bunittest\.(?:main|TextTestRunner)\b|\bstartVitest\s*\(|\brunCLI\s*\(")
LITERAL_RE = re.compile(r"\s*[rbfRBF]{0,2}[\"'`\[]")
INERT_LINE_RE = re.compile(
    r"^[\s(){}\[\];,]*$|^\s*(?:(?:print|puts|echo|console\.\w+|process\.exit|sys\.exit|exit|die)\b|import\b|from\b|use\b|require\b"
    r"|pass\b|def main\(|main\(|if __name__|(?:const|let|var)\s.*\brequire\()"
)


def _patterns(path):
    kind = ext(path)
    return _COMMENTS.get(kind, _SLASH_COMMENTS), _STRINGS.get(kind, _QUOTED + "|" + _BACKTICK)


def code_only(path, text):
    """The text with comments and string contents blanked. Line numbers stay the same."""
    comments, strings = _patterns(path)
    return re.sub("(?s)" + strings + "|" + comments, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def only_prints(path, text):
    """True when a program does nothing but import, print and exit."""
    return all(INERT_LINE_RE.match(part) for part in re.split(r"[\n;]", code_only(path, text)))


def _string_value(token):
    token = re.sub(r"^\$", "", token)
    for quote in ('"""', "'''"):
        if token.startswith(quote):
            return token[3:].replace(quote, "")
    return re.sub(r"\\(.)", r"\1", token[1:].rstrip(token[0]))


def executed_commands(path, text):
    """Shell commands a program runs: the strings inside calls such as subprocess.run(...) and execSync(...).

    A program that runs a command held in a variable also gets its lists of strings read, as in CHECKS = [["pytest", "-q"]].
    """
    comments, strings = _patterns(path)
    runs_backticks = ext(path) in (".rb", ".pl", ".php")
    token_re = re.compile(
        r"(?s)(?P<comment>%s)|(?P<direct>%s)|(?P<string>%s)|(?P<call>%s)|(?P<open>[(\[{])|(?P<close>[)\]}])"
        % (comments, ("" if runs_backticks else r"\$") + _BACKTICK, strings, EXEC_CALL)
    )
    commands, lists, frames, calls, from_variable = [], [], [], [], False
    for m in token_re.finditer(text):
        kind, token = m.lastgroup, m.group(0)
        if kind == "direct":
            commands.append(_string_value(token))
        elif kind == "string":
            for frame in calls[-1:] + (frames[-1:] if frames and frames[-1][0] == "[" else []):
                frame[1].append(_string_value(token))
        elif kind == "call":
            frames.append(("call", []))
            calls.append(frames[-1])
            from_variable = from_variable or not LITERAL_RE.match(text[m.end() : m.end() + 200])
        elif kind == "open":
            frames.append((token, []))
        elif kind == "close" and frames:
            opened, values = frames.pop()
            if opened == "call":
                calls.pop()
                commands.append(" ".join(values))
            elif opened == "[" and len(values) > 1:
                lists.append(" ".join(values))
    if TEST_API_RE.search(code_only(path, text)):
        commands.append("pytest")
    return [c for c in commands + (lists if from_variable else []) if c]
