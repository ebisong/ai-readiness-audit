"""ai-readiness-audit helper: the commands a CI file runs, without its job names, labels and comments."""

import re

# The keys that hold commands in GitHub, GitLab, CircleCI, Azure, Bitbucket, Travis, Buildkite and AppVeyor files.
COMMAND_KEYS = (
    "run|command|commands|script|before_script|after_script|after_success|bash|pwsh|powershell|test_script|build_script|before_test|after_test|customCommand"
)
GITHUB_KEYS = "run|command"
ITEM_KEY_RE = re.compile(r"^(?:cmd|ps|sh|pwsh|bash|command)\s*:\s+")
# Longer lines are generated or hostile, not commands a person wrote.
MAX_LINE = 2000
BLOCK_RE = re.compile(r"^[|>][+\-0-9]*\s*(#.*)?$")
JENKINS_RE = re.compile(
    r"\b(?:sh|bat|pwsh|powershell)\b[ \t]*(?:\(\s*)?(?:[^'\"\n]{0,200}?\bscript\s*:\s*)?(\"\"\"(?:.|\n)*?\"\"\"|'''(?:.|\n)*?'''|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')"
)


def _indent(line):
    return len(line) - len(line.lstrip())


def _unquote(value):
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"" and value[0] not in value[1:-1].replace('\\"', ""):
        return value[1:-1].replace('\\"', '"')
    return value


def _nested(lines, i, column):
    """The lines after i that are indented deeper than column, with the index where they end."""
    j = i + 1
    while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > column):
        j += 1
    return lines[i + 1 : j], j


def _scalar(value, lines, i, column):
    """A YAML value that starts on line i: inline, a flow list, or a block. A nested mapping has no value of its own."""
    nested, _ = _nested(lines, i, column)
    if BLOCK_RE.match(value):
        return [(" " if value[0] == ">" else "\n").join(ln.strip() for ln in nested)]
    if value.startswith("["):
        flow = " ".join([value] + [ln.strip() for ln in nested])
        return [a or b or c for a, b, c in re.findall(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'|([^\[\],'\"\s][^\[\],]*)", flow)]
    if value and value[0] not in "#&*{!":
        return [_unquote(" ".join([value] + [ln.strip() for ln in nested]))]
    return []


def yaml_values(text, keys):
    """Values of the given keys anywhere in a YAML file, as (key, [items]) in file order."""
    key_re = re.compile(r"^(\s*(?:-\s+)?)(['\"]?)(%s)\2\s*:(?:\s+(.*))?$" % keys)
    lines, out, i = text.splitlines(), [], 0
    while i < len(lines):
        m = key_re.match(lines[i])
        if not m:
            i += 1
            continue
        column, value = len(m.group(1)), (m.group(4) or "").strip()
        items = _scalar(value, lines, i, column)
        j = i + 1
        if value and value[0] not in "#&":
            if BLOCK_RE.match(value):
                j = _nested(lines, i, column)[1]
        else:
            # A list may sit at the same column as its key. A mapping is left for the main loop.
            while j < len(lines) and (not lines[j].strip() or lines[j].lstrip().startswith("#")):
                j += 1
            dash = _indent(lines[j]) if j < len(lines) else -1
            if dash >= _indent(lines[i]) and lines[j].lstrip().startswith("- ") and (dash >= column or not m.group(1).strip()):
                while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) >= dash):
                    if _indent(lines[j]) == dash and not lines[j].lstrip().startswith(("-", "#")):
                        break
                    item = re.match(r"^\s*-\s+(.*)$", lines[j]) if _indent(lines[j]) == dash else None
                    if item:
                        items += _scalar(ITEM_KEY_RE.sub("", item.group(1).strip()), lines, j, dash)
                    j += 1
            else:
                j = i + 1
        out.append((m.group(3), items))
        i = j
    return out


def _cloudbuild(text):
    # Each step names an image and may name an entrypoint; its args are the rest of one command.
    out = []
    for block in re.split(r"(?m)^\s*-\s+(?=(?:name|id|args|entrypoint)\s*:)", text):
        values = dict((k, v) for k, v in yaml_values(block, "name|entrypoint|args") if v)
        program = (values.get("entrypoint") or [values.get("name", [""])[0].split("/")[-1].split(":")[0]])[0]
        args = values.get("args", [])
        out += [" ".join([program] + args)] + [a for a in args if " " in a]
    return out


def ci_commands(path, text):
    """The shell text a CI file (or a local GitHub action) runs."""
    if path.endswith((".sh", ".bash")):
        return [text]
    if path == "Jenkinsfile":
        code = "\n".join(ln for ln in text.splitlines() if len(ln) <= MAX_LINE and not ln.lstrip().startswith("//"))
        return [re.sub(r"^('''|\"\"\"|'|\")|('''|\"\"\"|'|\")$", "", s) for s in JENKINS_RE.findall(code)]
    if path.startswith("cloudbuild"):
        return _cloudbuild(text)
    out = []
    for key, items in yaml_values(text, GITHUB_KEYS if path.startswith(".github/") else COMMAND_KEYS):
        out += ["npm " + s for s in items] if key == "customCommand" else items
    return out
