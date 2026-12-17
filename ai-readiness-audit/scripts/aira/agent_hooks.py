"""ai-readiness-audit helper: agent hook files committed in the repository (Claude Code, Cursor, plugin hooks)."""

import json
import re

from .common import read_text


def agent_hook_files_list(files):
    out = []
    for f in files:
        if f in (
            ".claude/settings.json",
            ".claude/settings.local.json",
            ".cursor/hooks.json",
            "hooks/hooks.json",
            ".codex/hooks.json",
        ):
            out.append(f)
        elif re.search(r"(^|/)hooks/[^/]+\.json$", f) and re.search(r"(^|/)(plugins?|\.claude|\.cursor)/", f):
            out.append(f)
    return sorted(set(out))


def agent_hooks_detail(repo, files, fset):
    found = []
    for f in agent_hook_files_list(files):
        t = read_text(repo, f) or ""
        events = []
        try:
            j = json.loads(t)
            h = j.get("hooks", j) if isinstance(j, dict) else {}
            if isinstance(h, dict):
                events = sorted(k for k in h.keys() if isinstance(k, str))
        except Exception:
            events = sorted(
                set(
                    re.findall(
                        r'"(PreToolUse|PostToolUse|Stop|SubagentStop|SessionStart|UserPromptSubmit|Notification|PreCompact|beforeShellExecution|afterFileEdit)"',
                        t,
                    )
                )
            )
        has_hooks = '"hooks"' in t or bool(events)
        if has_hooks:
            cmds = re.findall(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)"', t)
            found.append({"file": f, "events": events[:15], "commands_count": len(cmds)})
    return {
        "agent_hooks_found": found,
        "locations_checked": [
            ".claude/settings.json",
            ".claude/settings.local.json",
            ".cursor/hooks.json",
            "hooks/hooks.json",
            "plugins/*/hooks/*.json",
            "**/hooks/hooks.json",
        ],
        "note": "Only hooks committed in the repository can be seen. User-level hooks (for example ~/.claude/settings.json) and hooks installed outside the repo are not measured.",
    }
