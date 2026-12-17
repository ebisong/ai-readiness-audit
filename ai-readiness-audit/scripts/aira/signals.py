"""ai-readiness-audit helper: signals."""

import os
import re

from .common import ext, line_count, read_text


def detect_languages(files, fset):
    langs = []
    if "package.json" in fset or any(ext(f) in {".ts", ".tsx", ".js", ".jsx"} for f in files):
        langs.append("javascript/typescript")
    if "pyproject.toml" in fset or "setup.py" in fset or "requirements.txt" in fset or any(f.endswith(".py") for f in files):
        langs.append("python")
    if "go.mod" in fset:
        langs.append("go")
    if "Cargo.toml" in fset:
        langs.append("rust")
    if "Gemfile" in fset:
        langs.append("ruby")
    if any(f.endswith((".java", ".kt")) for f in files):
        langs.append("jvm")
    if any(f.endswith(".csproj") for f in files):
        langs.append("dotnet")
    if "composer.json" in fset:
        langs.append("php")
    return langs


def type_strictness(repo, files, fset, langs):
    res = {"typed_language_or_config": False, "strict": None, "evidence": []}
    tscs = [f for f in files if os.path.basename(f).startswith("tsconfig") and f.endswith(".json") and "/" not in f] or [
        f for f in files if os.path.basename(f).startswith("tsconfig") and f.endswith(".json")
    ][:3]
    if tscs:
        res["typed_language_or_config"] = True
        strict_found = False
        for f in tscs[:4]:
            t = read_text(repo, f) or ""
            t2 = re.sub(r"//.*", "", t)
            if re.search(r'"strict"\s*:\s*true', t2):
                strict_found = True
                res["evidence"].append(f + ': "strict": true')
            elif re.search(r'"extends"\s*:\s*"[^"]*strict', t2):
                strict_found = True
                res["evidence"].append(f + ": extends a strict base config")
            else:
                res["evidence"].append(f + ": no explicit strict setting")
        res["strict"] = strict_found
    if (
        "mypy.ini" in fset
        or "pyrightconfig.json" in fset
        or ("pyproject.toml" in fset and re.search(r"\[tool\.(mypy|pyright)", read_text(repo, "pyproject.toml") or ""))
    ):
        res["typed_language_or_config"] = True
        txt = " ".join((read_text(repo, f) or "") for f in ["mypy.ini", "pyrightconfig.json", "pyproject.toml"] if f in fset)
        st = bool(re.search(r"(?i)strict\s*=\s*(true|1)|typeCheckingMode\s*=\s*[\"']strict", txt))
        res["strict"] = bool(res["strict"]) or st
        res["evidence"].append("python type checker config" + (" (strict)" if st else ""))
    if "go" in langs or "rust" in langs:
        res["typed_language_or_config"] = True
        res["strict"] = True if res["strict"] is None else res["strict"]
        res["evidence"].append("statically typed language (" + ", ".join(l for l in langs if l in ("go", "rust")) + ")")
    if "jvm" in langs or "dotnet" in langs:
        res["typed_language_or_config"] = True
        res["evidence"].append("statically typed language")
    return res


BT = chr(96)


CMD_TOKEN_RE = re.compile(
    r"(BTBTBT)([^BT]+?)(BTBTBT)|BT([^BT\n]+)BT|(?:^|\n)\s*(?:\$\s*)?((?:npm|pnpm|yarn|bun|npx|pytest|python3? -m pytest|go test|cargo (?:test|clippy|fmt)|make|ruff|mypy|eslint|tsc|deno|bundle exec|mvn|gradle|\./gradlew|dotnet)\b[^\n]*)".replace(
        "BT", BT
    ),
)


def agent_instruction_analysis(repo, files, fset, pkg_scripts, makefile_targets):
    paths = [
        f
        for f in files
        if os.path.basename(f) in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules")
        or f == ".github/copilot-instructions.md"
        or f.startswith(".cursor/rules/")
        or f.startswith(".github/instructions/")
        or (f.startswith(".claude/") and f.endswith(".md"))
    ]
    out = {
        "files": [],
        "commands_referenced": [],
        "commands_missing_in_repo": [],
        "mentions_boundaries": False,
        "mentions_tests_must_pass": False,
    }
    known_bins = {
        "pytest",
        "go",
        "cargo",
        "make",
        "ruff",
        "mypy",
        "eslint",
        "tsc",
        "deno",
        "npx",
        "mvn",
        "gradle",
        "./gradlew",
        "bundle",
        "dotnet",
        "python",
        "python3",
        "black",
        "prettier",
        "biome",
        "pnpm",
        "npm",
        "yarn",
        "bun",
    }
    for p in sorted(paths):
        t = read_text(repo, p) or ""
        entry = {"path": p, "lines": line_count(t), "commands": []}
        for m in CMD_TOKEN_RE.finditer(t):
            cmd = (m.group(2) or m.group(4) or m.group(5) or "").strip()
            if not cmd or len(cmd) > 160:
                continue
            first = cmd.split()[0] if cmd.split() else ""
            if first not in known_bins and not first.startswith("./"):
                continue
            entry["commands"].append(cmd)
        entry["commands"] = sorted(set(entry["commands"]))[:30]
        entry["mentions_boundaries"] = bool(
            re.search(
                r"(?i)\b(do not|don't|never|must not|avoid|only modify|without asking|boundaries|forbidden|off[- ]limits)\b",
                t,
            )
        )
        entry["mentions_tests_must_pass"] = bool(
            re.search(
                r"(?i)(tests?|lint|type[- ]?check|checks?)\b[^.\n]{0,60}\b(must|should|need to|have to)\b[^.\n]{0,30}\bpass|"
                r"\brun\b[^.\n]{0,40}\b(tests?|lint|type[- ]?check)|before (committing|finishing|marking)",
                t,
            )
        )
        out["mentions_boundaries"] = out["mentions_boundaries"] or entry["mentions_boundaries"]
        out["mentions_tests_must_pass"] = out["mentions_tests_must_pass"] or entry["mentions_tests_must_pass"]
        out["files"].append(entry)
        for cmd in entry["commands"]:
            status = "unknown"
            parts = cmd.split()
            script = None
            if parts[0] in ("npm", "pnpm", "yarn", "bun"):
                rest = parts[1:]
                if rest and rest[0] in ("run", "run-script"):
                    rest = rest[1:]
                if rest and rest[0] in ("test", "t"):
                    script = "test"
                elif rest and rest[0] not in ("install", "i", "ci", "add", "exec", "dlx", "x"):
                    script = rest[0]
                if script is not None:
                    if "package.json" not in fset:
                        status = "missing"
                    else:
                        status = "exists" if script in pkg_scripts else "missing"
            elif parts[0] == "make" and len(parts) > 1 and not parts[1].startswith("-"):
                status = "exists" if parts[1] in makefile_targets else "missing"
            elif parts[0].startswith("./"):
                status = "exists" if parts[0][2:] in fset else "missing"
            rec = {"command": cmd, "in_file": p, "status": status}
            out["commands_referenced"].append(rec)
            if status == "missing":
                out["commands_missing_in_repo"].append(rec)
    return out


ROLE_WORDS = {
    "spec writer": r"spec[\s_-]?writer|specification[\s_-]?writer|requirements[\s_-]?writer",
    "test planner": r"test[\s_-]?planner|test[\s_-]?plan(?:ning)?[\s_-]?agent",
    "planner": r"\bplanner\b|planning[\s_-]?agent",
    "builder": r"\bbuilder\b|implementer|coding[\s_-]?agent|developer[\s_-]?agent",
    "reviewer": r"\breviewer\b|review[\s_-]?agent|code[\s_-]?reviewer",
}


AGENT_DIR_RE = re.compile(
    r"(^|/)(\.claude/(agents|commands|skills)|agents?|briefs|roles|\.agents|\.codex|\.cursor/(agents|rules)|\.github/(agents|prompts))(/|$)",
    re.I,
)


def harness_signals(repo, files, fset):
    ai_files = [
        f
        for f in files
        if os.path.basename(f) in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules")
        or f == ".github/copilot-instructions.md"
        or f.startswith(".cursor/rules/")
        or f.startswith(".github/instructions/")
    ]
    role_files = []
    roles_found = {}
    for f in files:
        if not f.lower().endswith((".md", ".mdc", ".txt", ".yaml", ".yml")):
            continue
        in_agent_dir = bool(AGENT_DIR_RE.search(f))
        name_hit = None
        for role, rx in ROLE_WORDS.items():
            if re.search(rx, os.path.basename(f), re.I) or (in_agent_dir and re.search(rx, f, re.I)):
                name_hit = role
                break
        if in_agent_dir or name_hit:
            if in_agent_dir or re.search(r"(?i)brief|agent|role|worker", f):
                role_files.append(f)
        if name_hit:
            roles_found.setdefault(name_hit, []).append(f)
    # roles named inside instruction files
    roles_in_instructions = {}
    for f in ai_files + role_files:
        t = read_text(repo, f) or ""
        for role, rx in ROLE_WORDS.items():
            if re.search(rx, t, re.I):
                roles_in_instructions.setdefault(role, []).append(f)
    subagents = [f for f in files if f.startswith(".claude/agents/")]
    briefs = sorted(set(f for f in role_files if re.search(r"(?i)brief", f)))
    return {
        "instruction_files": sorted(ai_files),
        "subagent_definitions": sorted(subagents),
        "role_or_brief_files": sorted(set(role_files))[:40],
        "brief_files": briefs[:40],
        "roles_by_file_name": {k: sorted(v)[:5] for k, v in sorted(roles_found.items())},
        "roles_named_in_instructions_or_briefs": {k: sorted(set(v))[:5] for k, v in sorted(roles_in_instructions.items())},
        "note": "Instruction and brief files are guidance. They are scored separately and never counted as enforcement.",
    }


def environment_signals(repo, files, fset):
    compose = [f for f in files if re.match(r"(?i)(^|/)(docker-)?compose(\.[a-z0-9_-]+)?\.ya?ml$", f)]
    dockerfiles = [f for f in files if re.match(r"(?i)(^|/)Dockerfile(\..+)?$|(^|/)Containerfile$", f)]
    devcontainer = [f for f in files if f.startswith(".devcontainer/") or f == ".devcontainer.json"]
    makefiles = [f for f in files if os.path.basename(f) in ("Makefile", "makefile", "justfile", "Justfile", "Taskfile.yml", "Taskfile.yaml")]
    setup_scripts = [
        f
        for f in files
        if re.match(r"(?i)^(scripts|bin|tools)/.*(setup|bootstrap|dev|start|init|seed)", f) or re.match(r"(?i)^(setup|bootstrap|dev)\.(sh|py|js|ts)$", f)
    ]
    seeds = [f for f in files if re.search(r"(?i)(^|/)seeds?(/|$)|(^|/)seed[._-]", f) and not re.match(r"(?i)^(tests?|spec|__tests__)/", f)]
    env_examples = [f for f in files if re.match(r"(?i)(^|/)\.env\.(example|sample|template|defaults?)$|(^|/)env\.(example|sample)$", f)]
    tool_versions = [f for f in files if os.path.basename(f) in (".nvmrc", ".tool-versions", ".python-version", "mise.toml", ".node-version", ".ruby-version")]
    readme_setup = False
    for f in files:
        if re.match(r"(?i)^readme(\.[a-z]+)?$", f):
            readme_setup = bool(
                re.search(
                    r"(?i)getting started|quick ?start|installation|setup|running locally|development",
                    read_text(repo, f) or "",
                )
            )
    return {
        "compose_files": compose,
        "dockerfiles": dockerfiles,
        "devcontainer": devcontainer,
        "makefile_or_task_runner": makefiles,
        "setup_scripts": setup_scripts[:15],
        "seed_data": seeds[:15],
        "env_example": env_examples,
        "tool_version_files": tool_versions,
        "readme_has_setup_section": readme_setup,
        "note": "Presence only. Whether the environment actually starts is not measured (the audit never runs project code).",
    }
