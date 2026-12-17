"""ai-readiness-audit helper: stable check ids, one per scored check, in the order each area lists them.

Ids key the fix library (fixes_*.py) and the report, so they must never be renumbered.
"""

CHECK_IDS = {
    "tests": ["tests.files", "tests.command", "tests.ci", "tests.ratio"],
    "architecture_fitness": ["arch_fitness.boundaries", "arch_fitness.types", "arch_fitness.coverage"],
    "static_checks": ["static.lint", "static.format", "static.lint_in_ci", "static.strict_types"],
    "gates": ["gates.ci", "gates.ci_on_pr", "gates.hooks", "gates.no_soft_fail"],
    "agent_instructions": [
        "instr.files",
        "instr.commands",
        "instr.no_missing_commands",
        "instr.run_checks",
        "instr.boundaries",
    ],
    "specs_decisions": ["specs.readme", "specs.adr", "specs.templates", "specs.docs"],
    "change_review": ["review.median_size", "review.large_commits", "review.pr_linked", "review.messages"],
    "agent_harness": ["harness.instructions", "harness.roles", "harness.two_roles", "harness.check_commands"],
    "boundary_policy": ["policy.adrs", "policy.boundary_adr", "policy.boundary_topics"],
    "architecture_enforcement": ["arch.check_exists", "arch.in_ci", "arch.in_local_gate", "arch.contract_tests"],
    "guard_proof": ["proof.tests_of_checks", "proof.planted_violations"],
    "code_hygiene_guards": ["hygiene.tool", "hygiene.in_pr_ci", "hygiene.in_local_gate", "hygiene.two_categories"],
    "environment": ["env.container", "env.runner", "env.example", "env.reproducible"],
    "context_size": ["context.median", "context.soft_budget", "context.hard_budget", "context.depth"],
}


def build_area(key, name, checks, gaps, **extra):
    """checks: [(points, ok, evidence)]; gaps: [(ok, text)] aligned with checks. Score is capped at 3."""
    ids = CHECK_IDS[key]
    if len(ids) != len(checks) or len(gaps) != len(checks):
        raise ValueError("check ids out of step for area " + key)
    pts = sum(p for p, ok, _ in checks if ok)
    area = {"key": key, "name": name}
    area.update(extra)
    area.update(
        {
            "score": min(3, pts),
            "max": 3,
            "checks": [{"id": ids[i], "points": p, "met": bool(ok), "evidence": ev} for i, (p, ok, ev) in enumerate(checks)],
            "gaps": [g for ok, g in gaps if not ok],
            "failed_checks": [{"id": ids[i], "gap": g} for i, (ok, g) in enumerate(gaps) if not ok],
        }
    )
    return area
