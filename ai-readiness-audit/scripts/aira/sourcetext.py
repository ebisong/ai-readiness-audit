"""ai-readiness-audit helper: tell code from comments and strings, and find the commands that code runs."""

import re
import shlex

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
# Where a value goes from one name to another: loops, assignments and function parameters, as (to, from).
FLOW_RES = [
    re.compile(r"\bfor\s+([^\n]{1,100}?)\s+in\s+([^\n:]{1,200})"),
    re.compile(r"\bfor\s*\(\s*(?:const|let|var)\s+([^\n]{1,100}?)\s+of\s+([^\n)]{1,200})"),
    re.compile(r"(?m)^[ \t]*(?:(?:const|let|var)\s+)?(\w[\w, ]{0,80}?)\s*=\s*([^\n=][^\n]{0,200})"),
]
EACH_RE = re.compile(r"\b(\w+)\.(?:forEach|map)\(\s*(?:async\s*)?\(?([^)=]{0,100})")
FUNCTION_RES = [re.compile(r"\b(?:def|function)\s+(\w+)\s*\(([^)]{0,200})"), re.compile(r"\b(\w+)\s*=\s*(?:async\s*)?\(([^)]{0,200})\)\s*=>")]
OWNER_RE = re.compile(r"(\w+)\s*(?::[^=\n]{0,80})?=\s*$|(\w+)\s*$")
MAX_FLOW_STEPS = 10
# A script that starts tests is small. Only the start of a huge file is read, to keep the audit fast.
MAX_SOURCE = 200_000
PRINT_NAME = r"\b(?:print|puts|echo|console\.\w+|process\.exit|sys\.exit|exit|die)\b"
INERT_LINE_RE = re.compile(
    r"^[\s(){}\[\];,]*$|^\s*(?:(?:" + PRINT_NAME + r")|import\b|from\b|use\b|require\b"
    r"|pass\b|def main\(|main\(|if __name__|(?:const|let|var)\s.*\brequire\()"
)


def _patterns(path):
    kind = ext(path)
    return _COMMENTS.get(kind, _SLASH_COMMENTS), _STRINGS.get(kind, _QUOTED + "|" + _BACKTICK)


def code_only(path, text):
    """The text with comments and string contents blanked. Line numbers stay the same."""
    comments, strings = _patterns(path)
    return re.sub("(?s)" + strings + "|" + comments, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _inert(part):
    # A print call can still run something, as in console.log(assert.equal(1, 2)).
    calls = re.sub(r"\brequire\s*\(\s*\)", "", re.sub(PRINT_NAME, "", part))
    return bool(INERT_LINE_RE.match(part)) and (not re.match(r"\s*(?:%s)" % PRINT_NAME, part) or not re.search(r"\w\s*\(", calls))


def only_prints(path, text):
    """True when a program does nothing but import, print and exit."""
    return all(_inert(part) for part in re.split(r"[\n;]", code_only(path, text)))


def _string_value(token):
    token = re.sub(r"^\$", "", token)
    for quote in ('"""', "'''"):
        if token.startswith(quote):
            return token[3:].replace(quote, "")
    return re.sub(r"\\(.)", r"\1", token[1:].rstrip(token[0]))


def _names(text):
    return set(re.findall(r"[A-Za-z_]\w*", text))


def _sources(names, code):
    """The given names, plus every name whose value can reach them."""
    # Long gaps carry no meaning and make the patterns slow.
    code = re.sub(r"\n\s+", "\n", re.sub(r"[^\S\n]+", " ", code))
    flows = [(_names(to), _names(source)) for rx in FLOW_RES for to, source in rx.findall(code)]
    flows += [(_names(to), {source}) for source, to in EACH_RE.findall(code)]
    flows += [(_names(parameters), {function}) for rx in FUNCTION_RES for function, parameters in rx.findall(code)]
    names = set(names)
    for _ in range(MAX_FLOW_STEPS):
        reached = set().union(*(source for to, source in flows if to & names)) - names
        if not reached:
            break
        names |= reached
    return names


def _command_text(values):
    """Shell text for a call's strings, given as (string, whether it is one argument of a list)."""
    listed = [value for value, is_argument in values if is_argument]
    if listed and len(listed) == len(values) and re.search(r"\s", listed[0]):
        # No program has a space in its name, so this is a list of whole commands.
        return "\n".join(listed)
    return " ".join(shlex.quote(value) if is_argument else value for value, is_argument in values)


def executed_commands(path, text):
    """Shell commands a program runs: the strings inside calls such as subprocess.run(...) and execSync(...).

    A list of strings also counts when it can reach such a call through variables, as in CHECKS = [["pytest", "-q"]].
    """
    text = text[:MAX_SOURCE]
    comments, strings = _patterns(path)
    runs_backticks = ext(path) in (".rb", ".pl", ".php")
    token_re = re.compile(
        r"(?s)(?P<comment>%s)|(?P<direct>%s)|(?P<string>%s)|(?P<call>%s)|(?P<open>[(\[{])|(?P<close>[)\]}])"
        % (comments, ("" if runs_backticks else r"\$") + _BACKTICK, strings, EXEC_CALL)
    )
    commands, lists, frames, calls, executed = [], [], [], [], set()
    for m in token_re.finditer(text):
        kind, token = m.lastgroup, m.group(0)
        if kind == "direct":
            commands.append(_string_value(token))
        elif kind == "string":
            for frame in calls[-1:] + (frames[-1:] if frames and frames[-1][0] == "[" else []):
                # system("a", "b") passes separate arguments too. A later part of "a" + "b" is still shell text.
                frame[1].append((_string_value(token), frames[-1][0] == "[" or text[max(0, m.start() - 80) : m.start()].rstrip().endswith(",")))
        elif kind == "call":
            frames.append(("call", [], ""))
            calls.append(frames[-1])
            executed |= _names(text[m.end() : m.end() + 200].split(")")[0])
        elif kind == "open":
            owner = OWNER_RE.search(text[max(0, m.start() - 120) : m.start()])
            frames.append((token, [], (owner.group(1) or owner.group(2)) if owner else ""))
        elif kind == "close" and frames:
            owners = {owner for _, _, owner in frames[-MAX_FLOW_STEPS:]}
            opened, values, _ = frames.pop()
            if opened == "call":
                calls.pop()
                commands.append(_command_text(values))
            elif opened == "[" and len(values) > 1:
                lists.append((_command_text(values), owners))
    if TEST_API_RE.search(code_only(path, text)):
        commands.append("pytest")
    names = _sources(executed, code_only(path, text)) if lists and executed else set()
    return [c for c in commands + [c for c, owners in lists if owners & names] if c]
