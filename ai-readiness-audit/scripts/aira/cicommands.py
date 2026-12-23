"""ai-readiness-audit helper: the commands a CI file runs, without its job names, labels and comments."""

import re
import textwrap

# The keys that hold commands in GitHub, GitLab, CircleCI, Azure, Bitbucket, Travis, Buildkite and AppVeyor files.
COMMAND_KEYS = (
    "run|command|commands|script|before_script|after_script|after_success|bash|pwsh|powershell|test_script|build_script|before_test|after_test|customCommand"
)
GITHUB_KEYS = "run|command"
# Mappings that hold settings, so a key inside them is never a command.
# Actions that run their "command" input. What another action does with it can't be seen from the workflow.
RUNS_ITS_INPUT_RE = re.compile(r"(?i)^(?!\./).*(retry|run|exec|command|cypress)")
SETTINGS = {"env", "environment", "variables", "labels", "outputs", "matrix"}
ITEM_KEY_RE = re.compile(r"^(?:cmd|ps|sh|pwsh|bash|command)\s*:\s+")
# Longer lines are generated or hostile, not commands a person wrote.
MAX_LINE = 2000
MAX_STEP_LINES = 200
UNKNOWN_FOLDER = "-"
FOLDER_RE = re.compile(r"^(\s*(?:-\s+)?)(?:working-directory|working_directory|workingDirectory)\s*:\s+(.+)$")
QUOTED_RE = re.compile(r"^(?:\"((?:[^\"\\]|\\.)*)\"|'((?:[^']|'')*)')\s*(?:#.*)?$", re.S)
BLOCK_RE = re.compile(r"^[|>][+\-0-9]*\s*(#.*)?$")
JENKINS_RE = re.compile(
    r"\b(?:sh|bat|pwsh|powershell)\b[ \t]*(?:\(\s*)?(?:[^'\"\n]{0,200}?\bscript\s*:\s*)?(\"\"\"(?:.|\n)*?\"\"\"|'''(?:.|\n)*?'''|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')"
)


def _indent(line):
    return len(line) - len(line.lstrip())


def _unquote(value):
    """A quoted YAML value without its quotes and any comment after it. A plain value is left for the shell reader."""
    m = QUOTED_RE.match(value.strip())
    if not m:
        return value.strip()
    if m.group(1) is None:
        return m.group(2).replace("''", "'")
    return re.sub(r"\\(.)", lambda e: {"n": "\n", "t": "\t"}.get(e.group(1), e.group(1)), m.group(1))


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
        if value[0] == ">":
            return [" ".join(ln.strip() for ln in nested)]
        return [textwrap.dedent("\n".join(nested))]
    if value.startswith("["):
        flow = " ".join([value] + [ln.strip() for ln in nested])
        return [a or b or c for a, b, c in re.findall(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'|([^\[\],'\"\s][^\[\],]*)", flow)]
    if value and value[0] not in "#&*{!":
        return [_unquote(" ".join([value] + [ln.strip() for ln in nested]))]
    return []


def _parent_key(lines, i, column):
    """The key of the mapping that holds the key on line i."""
    for j in range(i - 1, max(-1, i - MAX_STEP_LINES), -1):
        m = re.match(r"^(\s*(?:-\s+)?)([\w\-]+)\s*:", lines[j])
        if m and len(m.group(1)) < column:
            return m.group(2)
    return ""


def _step_bounds(lines, i, column):
    """The first line of the step around line i, and where its keys at this column end."""
    first = i
    while (
        first
        and i - first < MAX_STEP_LINES
        and not re.match(r"^\s*-\s", lines[first])
        and (not lines[first - 1].strip() or _indent(lines[first - 1]) >= column - 2)
    ):
        first -= 1
    end = i + 1
    while end < min(len(lines), i + MAX_STEP_LINES) and (not lines[end].strip() or _indent(lines[end]) >= column):
        end += 1
    return first, end


def _step_folder(lines, i, column):
    """The working-directory set next to the key on line i."""
    for line in lines[slice(*_step_bounds(lines, i, column))]:
        m = FOLDER_RE.match(line)
        if m and len(m.group(1)) == column:
            return _unquote(m.group(2))
    return ""


def _action_of(lines, i):
    """The action of the step whose "with:" block holds line i."""
    depth = _indent(lines[i])
    for j in range(i, max(-1, i - MAX_STEP_LINES), -1):
        m = re.match(r"^(\s*(?:-\s+)?)with\s*:", lines[j])
        if m and len(m.group(1)) < depth:
            step = lines[slice(*_step_bounds(lines, j, len(m.group(1))))]
            return next((u.group(1) for u in (re.match(r"^\s*(?:-\s+)?uses\s*:\s*['\"]?([^'\"\s#]+)", ln) for ln in step) if u), "")
    return ""


def yaml_values(text, keys):
    """Values of the given keys anywhere in a YAML file, as (key, [items], folder, parent key) in file order."""
    # The folder is the step's own working directory, or "" when it sets none.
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
        parent = _parent_key(lines, i, column)
        parent = "action" if parent == "with" and RUNS_ITS_INPUT_RE.match(_action_of(lines, i)) else parent
        if parent not in SETTINGS:
            out.append((m.group(3), items, _step_folder(lines, i, column), parent))
        i = j
    return out


def _cloudbuild(text):
    # Each step names an image and may name an entrypoint; its args are the rest of one command.
    out = []
    for block in re.split(r"(?m)^[ \t]*-\s+(?=(?:name|id|args|entrypoint)\s*:)", text):
        values = {k: v for k, v, _, _ in yaml_values(block, "name|entrypoint|args") if v}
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
    # A default folder for a whole job or file is not matched to its steps, so their folder is unknown.
    default = UNKNOWN_FOLDER if re.search(r"(?m)^[ \t]*defaults\s*:", text) and "working-directory" in text else ""
    github = path.startswith(".github/")
    for key, items, folder, parent in yaml_values(text, GITHUB_KEYS if github else COMMAND_KEYS):
        # On GitHub "command" is only an input, and it counts for actions that run it, such as nick-fields/retry.
        if github and key == "command" and parent != "action":
            continue
        items = ["npm " + s for s in items] if key == "customCommand" else items
        if items:
            folder = folder.replace("'", "") or default
            out.append("\n".join((["cd '%s'" % folder] if folder else []) + items))
    return out
