"""ai-readiness-audit helper: ready-to-paste fixes for specs, agent harness and boundary policy, keyed by check id.

Each entry has a title and either one "any" variant or per-ecosystem variants ("js", "python", "go").
A variant is (file, language, snippet).
"""

from .fix_snippets import ADR, ADR_FIRST, AGENT_ROLE, CLAUDE_MD

FIXES_GUIDANCE = {
    "specs.readme": {
        "title": "Write a README an agent can work from",
        "any": (
            "Claude prompt",
            "text",
            """
Write README sections: what the product does, how to set up and run it locally, how to run the checks,
and the main folders and what each owns. Use only facts you can verify in the repo.
""",
        ),
    },
    "specs.adr": {
        "title": "Start recording architecture decisions",
        "any": ("docs/adr/0001-record-architecture-decisions.md", "markdown", ADR_FIRST),
    },
    "specs.templates": {
        "title": "Add a pull request template",
        "any": (
            ".github/pull_request_template.md",
            "markdown",
            """
## What changed and why

## How it was verified
- [ ] Tests added or updated
- [ ] npm run check passes locally

## Risk
What could break, and how we would notice.
""",
        ),
    },
    "specs.docs": {
        "title": "Add a CONTRIBUTING guide",
        "any": (
            "CONTRIBUTING.md",
            "markdown",
            """
# Contributing
1. Set up: make setup
2. Make a small change on a branch (aim for under 300 lines).
3. Run make check. It must pass.
4. Open a pull request using the template.
""",
        ),
    },
    "harness.instructions": {
        "title": "Add agent instructions",
        "any": ("CLAUDE.md (and the same text in AGENTS.md)", "markdown", CLAUDE_MD),
    },
    "harness.roles": {
        "title": "Give the reviewer role a written brief",
        "any": (
            ".claude/agents/reviewer.md",
            "markdown",
            AGENT_ROLE
            % (
                "reviewer",
                "Reviews a change against the spec and the boundaries in CLAUDE.md",
                "You review diffs. Check boundaries, missing tests and unverified claims.",
            ),
        ),
    },
    "harness.two_roles": {
        "title": "Separate planning from building",
        "any": (
            ".claude/agents/planner.md",
            "markdown",
            AGENT_ROLE
            % (
                "planner",
                "Turns a request into small, testable steps",
                "You plan. Split work into steps under 300 lines, each with the test that proves it.",
            ),
        ),
    },
    "harness.check_commands": {
        "title": "Name the check commands in the instructions",
        "any": (
            "CLAUDE.md (add)",
            "markdown",
            """
## Before you say you're done
Run npm run check (lint, types, tests, boundary check). If anything fails, fix it or say exactly what fails.
""",
        ),
    },
    "policy.adrs": {
        "title": "Record your first decisions as ADRs",
        "any": ("docs/adr/0001-record-architecture-decisions.md", "markdown", ADR_FIRST),
    },
    "policy.boundary_adr": {
        "title": "Write down the boundary policy",
        "any": (
            "docs/adr/0002-module-boundaries.md",
            "markdown",
            ADR
            % (
                "Module boundaries",
                "Agents and engineers wire modules together in ad-hoc ways.",
                "Core logic depends only on ports it owns. Adapters implement ports and are injected at startup. Allowed directions: "
                "api -> core -> ports; adapters -> ports. Existing exceptions stay until migrated; migrated modules cannot regress.",
            ),
        ),
    },
    "policy.boundary_topics": {
        "title": "Ask Claude to draft the boundary rules",
        "any": (
            "Claude prompt",
            "text",
            """
Read the import graph of src/. Draft an ADR that names each subsystem, its public entry point, the ports it owns,
and the dependency directions that are allowed. List the current violations separately as migration items.
""",
        ),
    },
}
