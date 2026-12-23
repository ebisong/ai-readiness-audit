"""ai-readiness-audit helper: which package.json scripts an npm, pnpm, yarn or bun command means."""

import json
import os

from .ciparse import load_package_scripts
from .citrace import PM_SKIP
from .common import read_text

PATH_OPTIONS = {"--prefix", "-C", "--cwd", "--dir"}
NAME_OPTIONS = {"--filter", "-F", "-w", "--workspace", "workspace"}
EVERY_PACKAGE = {"-r", "--recursive", "-ws", "--workspaces", "workspaces"}


def _package_names(repo, files):
    names = {}
    for f in files:
        if os.path.basename(f) == "package.json":
            try:
                name = json.loads(read_text(repo, f) or "{}").get("name")
            except (ValueError, AttributeError):
                name = None
            names[os.path.dirname(f)] = name if isinstance(name, str) else ""
    return names


def _parse(manager, rest):
    """Split the words after the package manager into plain words, folder options, package options and "every package"."""
    words, paths, names, every, option = [], [], [], False, None
    for w in rest:
        key, eq, value = w.partition("=")
        if option:
            (paths if option in PATH_OPTIONS else names).append(w)
            option = None
        elif manager == "pnpm" and w in ("-w", "--workspace-root"):
            paths.append("/")
        elif eq and key in PATH_OPTIONS | NAME_OPTIONS:
            (paths if key in PATH_OPTIONS else names).append(value)
        elif w in PATH_OPTIONS | NAME_OPTIONS:
            option = w
        elif w in EVERY_PACKAGE:
            every = True
        elif not w.startswith("-"):
            words.append("test" if w in ("t", "tst") else w)
    return words, paths, names, every


class Packages:
    def __init__(self, repo, files):
        self.scripts = load_package_scripts(repo, files)
        self.names = _package_names(repo, files)

    def _folders(self, cwd, paths, names, every):
        """The folders a command is aimed at, or None when that can't be told."""
        if names:
            wanted = [n.strip("./") for n in names]
            return [d for d, name in self.names.items() if any(w and (w in (d, name, os.path.basename(d)) or name.endswith("/" + w)) for w in wanted)] or None
        if every:
            return [d for d in self.names if d]
        if paths:
            cwd = "" if paths[-1] == "/" else os.path.normpath(os.path.join(cwd or "", paths[-1])).replace("./", "")
            cwd = "" if cwd == "." else cwd
        while cwd and cwd not in self.names:
            cwd = os.path.dirname(cwd)
        return None if cwd is None or cwd not in self.names else [cwd]

    def resolve(self, manager, rest, cwd):
        """(words from the script name on, [(folder, script text)]), or ([], []) when the command runs no script."""
        words, paths, names, every = _parse(manager, rest)
        explicit = [i for i, w in enumerate(words) if w in ("run", "run-script")]
        words = words[explicit[0] + 1 :] if explicit else words
        # Without "run", npm accepts only a few script names, and "ci" or "install" is never a script.
        if not words or not explicit and (words[0] in PM_SKIP or manager == "npm" and words[0] != "test"):
            return [], []
        found = sorted((d, body) for (d, key), body in self.scripts.items() if key == words[0])
        folders = self._folders(cwd, paths, names, every)
        # When the folder is unknown, or has no such script, any package's script with this name can count.
        return words, [s for s in found if folders and s[0] in folders] or found
