# AI-readiness audit: install and run

This free Claude Code skill checks how ready your codebase is for AI coding agents: whether automated checks constrain and verify an agent's work, and where an agent can currently break things without anything catching it.

**Runs entirely on your machine. No code leaves it.** It only reads files and git history. It never edits, commits or pushes your code, and never installs packages. It leaves your machine for one thing only, and only if you say yes: asking GitHub for the times and sizes of up to 30 recent merged pull requests. It writes two files in your repository: `ai-readiness-report.html` (open it in a browser) and `ai-readiness-report.md`.

## Option A: Claude Code (recommended)

1. Unzip `ai-readiness-audit.zip`. You get a folder named `ai-readiness-audit` containing `SKILL.md`.
2. Put that folder in one of these places:
   - **Personal (all your projects):** `~/.claude/skills/ai-readiness-audit/SKILL.md`
     ```
     mkdir -p ~/.claude/skills && unzip ai-readiness-audit.zip -d ~/.claude/skills
     ```
   - **Project (one repository):** `<repo>/.claude/skills/ai-readiness-audit/SKILL.md`
     ```
     mkdir -p .claude/skills && unzip ai-readiness-audit.zip -d .claude/skills
     ```
3. Open a terminal in the repository you want to audit and start Claude Code (`claude`).
4. Run `/ai-readiness-audit`, or ask: "Run an AI-readiness audit on this repo." It takes about 10 minutes.

The scripts need Python 3.8 or later (standard library only). Git is optional; without it, history-based checks are marked "not measured". For JavaScript/TypeScript repos Claude may ask whether to run knip if it is already installed; it installs nothing and you can say no.

## Option B: Claude app (claude.ai, desktop)

1. Turn on **Code execution and file creation** (Settings > Capabilities).
2. Upload `ai-readiness-audit.zip` as a skill (Customize > Skills > Upload a skill, or Plugins > Add > Upload plugin, depending on your version) and turn it on.
3. Give Claude the repository, for example a zip of the code, and ask: "Run the AI-readiness audit on this repository."

Claude Code gives the most complete result because it can read the full git history. In the Claude app the repository may arrive without history, so those checks are marked "not measured".

## Reading the reports

- **`ai-readiness-report.html`:** the first page is for leadership: score, enforcement score, three headline questions in red, amber or green, the top 3 risks and what each means for shipping speed and breakage. Below it: the area table, the fix plan with ready-to-paste fixes, a comparison with public repositories and the detailed findings. Use **Print / save as PDF** to share it.
- **`ai-readiness-report.md`:** the same content as Markdown, for engineers and coding agents.

See `examples/sample-report.md` for a sample from a public repository.
