# AI-readiness audit: install and run

This free Claude skill checks how ready your codebase is for AI coding agents: whether automated checks constrain and verify an agent's work, and where the agent can currently break things without anything catching it.

**It is read-only.** It only reads files and git history. It never edits, commits or pushes your code, never installs packages, and never sends data anywhere. The only file it writes is `ai-readiness-report.md` in your repository.

## Option A: Claude Code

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
4. Run `/ai-readiness-audit`, or ask: "Run an AI-readiness audit on this repo."

The helper script needs Python 3.8 or later (standard library only). Git is optional. If the script can't run, the skill still inspects the repository but marks scores as "not scored".

## Option B: Claude app (claude.ai, desktop or Cowork)

1. Make sure **Code execution and file creation** is on (Settings > Capabilities).
2. Click **Plugins** in the sidebar (or go to claude.ai/plugins), click **Add**, then **Upload plugin**, and upload `ai-readiness-audit.zip`.
   If you still see **Customize** in your sidebar: Customize > Skills > "+" > "+ Create skill" > "Upload a skill".
3. The skill appears under Your plugins. Turn it on.
4. Give Claude the repository, for example upload a zip of the code or connect the repository, and ask: "Run the AI-readiness audit on this repository."

Claude Code gives the most complete result, because it can read the full git history. In the Claude app the repository may arrive without git history; in that case history-based checks are marked "not measured".

## Reading the report

Open `ai-readiness-report.md` in the repository root:
- The first page is for leadership: three headline checks (agent harness, environment, CI), the score, the top 3 risks and the top 3 quick wins.
- Below that: detailed findings for engineers and a 30-day plan.

See `examples/sample-report.md` (inside the skill folder) for a sample from a public repository.
