"""ai-readiness-audit helper: the commands a CI file runs, without its job names, labels and comments."""

import re
import shlex

from .ciyaml import yaml_blocks, yaml_values

# The keys that hold commands in GitHub, GitLab, CircleCI, Azure, Bitbucket, Travis, Buildkite and AppVeyor files.
COMMAND_KEYS = "run|command|commands|script|before_script|after_script|after_success|bash|pwsh|powershell|test_script|build_script|before_test|after_test"
GITHUB_KEYS = "run|command"
JENKINS_RE = re.compile(
    r"\b(?:sh|bat|pwsh|powershell)\b[ \t]*(?:\(\s*)?(?:[^'\"\n]{0,200}?\bscript\s*:\s*)?(\"\"\"(?:.|\n)*?\"\"\"|'''(?:.|\n)*?'''|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')"
)
# Longer lines are generated or hostile, not commands a person wrote.
MAX_LINE = 2000
UNKNOWN_FOLDER = "-"
# What Travis runs when a file sets no script. Languages without a fixed default are left out.
TRAVIS_DEFAULTS = {
    "node_js": "npm test",
    "go": "go test ./...",
    "rust": "cargo test",
    "java": "mvn test",
    "groovy": "mvn test",
    "scala": "sbt test",
    "php": "phpunit",
}


def _quoted(words):
    return " ".join(shlex.quote(w) for w in words)


def _first(values, key, default=""):
    return (values.get(key) or [default])[0]


def _cloudbuild(text):
    """Each step names an image and may name an entrypoint. Its args stay separate words, as Cloud Build passes them."""
    out = []
    # The dash becomes a space, so the step's keys still line up.
    steps = re.sub(r"(?m)^([ \t]*)-(?=[ \t]+(?:name|id|args|entrypoint|script|dir)[ \t]*:)", "\0\\1 ", text)
    for block in steps.split("\0"):
        values = {}
        for key, items, _, _ in yaml_values(block, "name|entrypoint|args|script|dir"):
            values.setdefault(key, items)
        image, args = _first(values, "name"), values.get("args") or []
        if values.get("script"):
            command = _first(values, "script")
        elif values.get("entrypoint"):
            command = _quoted(values["entrypoint"][:1] + args)
        elif "cloud-builders/" in image:
            command = _quoted([image.split("/")[-1].split(":")[0]] + args)
        else:
            command = _quoted(args)
        folder = _first(values, "dir")
        out.append(("cd %s\n" % shlex.quote(folder) if folder else "") + command)
    return out


def _azure_tasks(text):
    """Commands run by Azure's own build and test tasks, read from each task's inputs."""
    out = []
    for name, block in yaml_blocks(text, "task"):
        inputs = {k: v for k, v, _, parent in yaml_values(block, "command|customCommand|goals|options|tasks") if parent == "inputs"}
        task = name.split("@")[0].lower()
        if task in ("dotnetcorecli", "go"):
            out.append(("go " if task == "go" else "dotnet ") + _first(inputs, "command"))
        elif task == "npm" and _first(inputs, "command") == "custom":
            out.append("npm " + _first(inputs, "customCommand"))
        elif task in ("vstest", "visualstudiotestplatformtest"):
            out.append("dotnet test")
        elif task == "maven":
            out.append("mvn %s %s" % (_first(inputs, "goals", "package"), _first(inputs, "options")))
        elif task == "gradle":
            out.append("gradle %s %s" % (_first(inputs, "tasks", "build"), _first(inputs, "options")))
    return out


def _jenkins(text):
    code = "\n".join(ln for ln in text.splitlines() if len(ln) <= MAX_LINE and not ln.lstrip().startswith("//"))
    # dir('web') { ... } changes the folder, and it is not matched to its steps.
    start = "cd %s\n" % UNKNOWN_FOLDER if re.search(r"\bdir\s*\(", code) else ""
    return [start + re.sub(r"^('''|\"\"\"|'|\")|('''|\"\"\"|'|\")$", "", s) for s in JENKINS_RE.findall(code)]


def _default_folder(text, github):
    """UNKNOWN_FOLDER when the file sets a folder that is not matched to its steps, such as a job default or a before_script."""
    if github:
        moved = re.search(r"(?m)^[ \t]*defaults\s*:", text) and "working-directory" in text
    else:
        moved = re.search(r"\b(?:cd|pushd)\s|\bworking_directory\s*:", text)
    return UNKNOWN_FOLDER if moved else ""


def ci_commands(path, text):
    """The shell text a CI file (or a local GitHub action) runs."""
    if path.endswith((".sh", ".bash")):
        return [text]
    if path == "Jenkinsfile":
        return _jenkins(text)
    if path.startswith("cloudbuild"):
        return _cloudbuild(text)
    github, azure = path.startswith(".github/"), path.startswith("azure-pipelines")
    default = _default_folder(text, github)
    out = _azure_tasks(text) if azure else []
    found = yaml_values(text, GITHUB_KEYS if github else COMMAND_KEYS)
    for key, items, folder, parent in found:
        # On GitHub "command" is only an input, and it counts for actions that run it, such as nick-fields/retry.
        # On Azure it is only a task's input, read above.
        if key == "command" and (azure or github and parent != "action"):
            continue
        if items:
            folder = folder.replace("'", "") or default
            out.append("\n".join((["cd '%s'" % folder] if folder else []) + items))
    if path == ".travis.yml" and not any(key == "script" for key, _, _, _ in found):
        languages = [v for _, items, _, _ in yaml_values(text, "language") for v in items]
        out += [TRAVIS_DEFAULTS.get(v, "") for v in languages[:1]]
    return out
