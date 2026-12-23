"""ai-readiness-audit helper: base scoring (areas carried into the method rubric)."""

import json

from .checks import build_area


def score_constraints(d, extra):
    """Score 7 areas, 0-3 each, from measured signals. Returns scores, evidence and gaps."""
    areas = []

    def area(key, name, checks, gap_templates):
        areas.append(build_area(key, name, checks, gap_templates))

    T = d["tests"]
    FF = d["evolvability_fitness_functions"]
    H = d["code_health"]
    DL = d["delivery"]
    DOC = d["docs"]
    ci = extra["ci_gates"]
    ai = extra["agent_instructions"]
    ts = extra["type_strictness"]

    has_tests = T["test_files"] > 0
    ratio = T["test_to_source_line_ratio"] or 0
    has_cmd = any(v for v in T["test_commands_or_config"].values())
    # A command or a CI step that runs no tests checks nothing, so it earns nothing.
    has_cmd = has_cmd and has_tests
    ci_tests = has_tests and bool(T["ci_files_mentioning_tests"])
    area(
        "tests",
        "Tests an agent can run and must pass",
        [
            (1, has_tests, "test files found: %d" % T["test_files"]),
            (
                1,
                has_cmd,
                "test command/config: %s" % (json.dumps(T["test_commands_or_config"]) if T["test_commands_or_config"] else "none found"),
            ),
            (1, ci_tests, "CI files that run tests: %s" % (", ".join(T["ci_files_mentioning_tests"]) or "none")),
            (1, ratio >= 0.5, "test-to-source line ratio: %s" % T["test_to_source_line_ratio"]),
        ],
        [
            (has_tests, "The agent can change behaviour and no automated test exists to catch a regression."),
            (has_cmd, "There is no single command that runs real tests, so the agent cannot reliably check its own work."),
            (ci_tests, "The agent can open a change that breaks existing behaviour and CI would not catch it."),
            (
                ratio >= 0.5,
                "Tests are thin relative to the code (ratio %s), so many agent edits land where nothing verifies them." % T["test_to_source_line_ratio"],
            ),
        ],
    )

    bounds = FF["architecture_boundary_or_cycle_checks"]
    typed = ts["typed_language_or_config"]
    cov = FF["coverage_measurement"]
    area(
        "architecture_fitness",
        "Architecture fitness functions and boundaries",
        [
            (2, bool(bounds), "boundary/cycle checks: %s" % (", ".join(bounds) or "none found")),
            (1, typed, "type checking available as a sensor: %s" % (", ".join(ts["evidence"]) or "no")),
            (1, bool(cov), "coverage measurement: %s" % (", ".join(cov) or "none found")),
        ],
        [
            (
                bool(bounds),
                "The agent can add imports across layers or create circular dependencies and nothing catches it.",
            ),
            (
                typed,
                "Without type checking, whole classes of agent mistakes (wrong shapes, missing fields) are left to human review.",
            ),
            (bool(cov), "Nothing measures whether agent changes leave code untested."),
        ],
    )

    lint = H["lint_config"]
    fmt = H["format_config"]
    area(
        "static_checks",
        "Linters, formatters and strict type checks",
        [
            (1, bool(lint), "lint config/scripts: %s" % (", ".join(lint) or "none found")),
            (1, bool(fmt), "format config/scripts: %s" % (", ".join(fmt) or "none found")),
            (1, bool(FF["ci_runs_lint"]), "CI runs lint: %s" % FF["ci_runs_lint"]),
            (1, ts["strict"] is True, "strict typing: %s" % ts["strict"]),
        ],
        [
            (bool(lint), "The agent can introduce known-bad patterns and no linter flags them."),
            (bool(fmt), "No formatter is configured, so style drift from agent edits is left to reviewers."),
            (bool(FF["ci_runs_lint"]), "Lint failures from agent changes are not checked in CI."),
            (
                ts["strict"] is True,
                "Type checking is missing or not strict, so type errors from agent edits may slip through.",
            ),
        ],
    )

    hooks = FF["pre_commit_hooks"]
    has_ci = bool(ci["ci_files"])
    soft = [e["location"] + (" (" + e["step"] + ")" if e.get("step") else "") for e in ci.get("allowed_to_fail_gate_steps", [])]
    area(
        "gates",
        "Pre-commit hooks and CI gates",
        [
            (1, has_ci, "CI config: %s" % (", ".join(ci["ci_files"]) or "none found")),
            (1, ci["runs_on_pull_request"], "CI runs on pull requests: %s" % ci["runs_on_pull_request"]),
            (
                1,
                bool(hooks) or bool(FF["agent_hooks_config"]),
                "git hooks: %s; agent hooks: %s" % (", ".join(hooks) or "none found", ", ".join(FF["agent_hooks_config"]) or "none found"),
            ),
            (
                1,
                has_ci and not soft,
                "steps that don't fail the build (continue-on-error / allow_failure / || true): %s" % (", ".join(soft) or "none"),
            ),
        ],
        [
            (has_ci, "There is no CI, so nothing automatically verifies agent changes before they merge."),
            (
                ci["runs_on_pull_request"],
                "CI does not appear to run on pull requests, so agent branches may merge unchecked.",
            ),
            (
                bool(hooks) or bool(FF["agent_hooks_config"]),
                "Nothing checks the agent's changes locally before they are committed or before the agent finishes.",
            ),
            (has_ci and not soft, "Some CI checks are allowed to fail, so they cannot stop a bad agent change."),
        ],
    )
    areas[-1]["not_measured"] = ["Whether branch protection requires CI to pass before merge (a GitHub/GitLab setting, not stored in the repo)."]

    has_aif = bool(ai["files"])
    cmds_ok = has_aif and bool(ai["commands_referenced"])
    no_missing = not ai["commands_missing_in_repo"]
    area(
        "agent_instructions",
        "Agent instruction files",
        [
            (1, has_aif, "instruction files: %s" % (", ".join(f["path"] for f in ai["files"]) or "none found")),
            (
                1,
                cmds_ok,
                "commands referenced: %d (%s)"
                % (
                    len(ai["commands_referenced"]),
                    "; ".join("%s [%s]" % (c["command"], c["status"]) for c in ai["commands_referenced"][:8]) or "none",
                ),
            ),
            (
                0,
                cmds_ok and no_missing,
                "commands named in instructions but missing in repo: %s"
                % ("; ".join("%s (%s)" % (c["command"], c["in_file"]) for c in ai["commands_missing_in_repo"]) or "none"),
            ),
            (
                1,
                ai["mentions_tests_must_pass"],
                "instructions say to run checks/tests: %s" % ai["mentions_tests_must_pass"],
            ),
            (
                1,
                ai["mentions_boundaries"],
                "instructions state boundaries (do not / never / must not): %s" % ai["mentions_boundaries"],
            ),
        ],
        [
            (
                has_aif,
                "The agent gets no repo-specific instructions, so it guesses the commands, conventions and limits.",
            ),
            (cmds_ok, "The instructions don't name the commands the agent should run to check its work."),
            (
                not ai["commands_missing_in_repo"],
                "The instructions name commands that don't exist in the repo, so the agent may run checks that fail or skip them.",
            ),
            (
                ai["mentions_tests_must_pass"],
                "The instructions don't tell the agent to run the checks and make them pass.",
            ),
            (ai["mentions_boundaries"], "The instructions don't say what the agent must not touch."),
        ],
    )

    readme = DOC["readme"]
    readme_ok = bool(readme) and readme[0]["lines"] >= 30
    adr = DOC["adr_or_decision_files"] + DOC["architecture_docs"]
    specs = DOC["pr_templates"] + DOC["issue_templates"]
    docs_ok = bool(DOC["docs_directories"] or DOC["contributing"])
    area(
        "specs_decisions",
        "Specs, docs and ADRs that pin intent",
        [
            (1, readme_ok, "README: %s" % (json.dumps(readme[0]) if readme else "none")),
            (1, bool(adr), "ADR/architecture docs: %s" % (", ".join(adr[:10]) or "none found")),
            (1, bool(specs), "PR/issue templates: %s" % (", ".join(specs[:6]) or "none found")),
            (
                1,
                docs_ok,
                "docs dir/contributing: %s" % (", ".join(DOC["docs_directories"] + DOC["contributing"]) or "none"),
            ),
        ],
        [
            (readme_ok, "There is no solid README, so the agent has little written intent to work from."),
            (bool(adr), "Architecture decisions aren't recorded, so the agent can undo them without knowing."),
            (bool(specs), "No PR or issue template pins down what a change must do and how it is verified."),
            (docs_ok, "Little supporting documentation for how the system fits together."),
        ],
    )

    n = DL.get("commits_analyzed", 0)
    if n:
        SO = DL.get("source_only") or DL
        med = SO["median_lines_changed_per_commit"]
        big = SO["share_commits_over_500_lines"]
        pr = DL["share_commits_linked_to_pr"]
        vague = DL["share_vague_commit_messages"]
        area(
            "change_review",
            "Small-change and review discipline",
            [
                (
                    1,
                    med <= 100,
                    "median source lines changed per commit (generated files excluded): %s; raw including generated: %s"
                    % (med, DL["median_lines_changed_per_commit"]),
                ),
                (
                    1,
                    big <= 0.05,
                    "share of commits over 500 source lines (generated excluded): %s; raw including generated: %s" % (big, DL["share_commits_over_500_lines"]),
                ),
                (1, pr >= 0.5, "share of commits linked to a pull request: %s" % pr),
                (1, vague <= 0.1, "share of vague commit messages: %s" % vague),
            ],
            [
                (med <= 100, "Changes are large on average, so each agent change is harder to review and verify."),
                (big <= 0.05, "Very large commits happen regularly; big agent diffs are where mistakes hide."),
                (pr >= 0.5, "Many commits aren't linked to a pull request, so review of agent work may be skipped."),
                (vague <= 0.1, "Vague commit messages make it hard to trace why a change was made."),
            ],
        )
        areas[-1]["not_measured"] = ["Whether pull requests were actually reviewed and approved (not visible in git history)."]
    else:
        areas.append(
            {
                "key": "change_review",
                "name": "Small-change and review discipline",
                "score": None,
                "max": 3,
                "checks": [],
                "gaps": [],
                "not_measured": ["No git history available."],
            }
        )

    for a in areas:
        if a["key"] == "agent_instructions" and not ai["files"]:
            a["gaps"] = a["gaps"][:1]
            a["failed_checks"] = a["failed_checks"][:1]
    for a in areas:
        if a["key"] == "agent_instructions" and ai["commands_missing_in_repo"] and a["score"] is not None:
            a["score"] = min(a["score"], 2)
            a["cap_note"] = "Capped at 2 because the instructions name commands that don't exist in the repo."

    scored = [a for a in areas if a["score"] is not None]
    total = sum(a["score"] for a in scored)
    max_total = 3 * len(scored)
    pct = int(round(100.0 * total / max_total)) if max_total else None
    grade = None
    if pct is not None:
        grade = "A" if pct >= 85 else "B" if pct >= 70 else "C" if pct >= 55 else "D" if pct >= 40 else "F"
    gaps = []
    for a in sorted(scored, key=lambda a: a["score"]):
        for g in a["gaps"]:
            gaps.append({"area": a["name"], "gap": g})
    return {
        "areas": areas,
        "total_points": total,
        "max_points": max_total,
        "overall_score_out_of_100": pct,
        "grade": grade,
        "areas_not_measured": [a["name"] for a in areas if a["score"] is None],
        "machine_verified_summary": "Overall score is the share of measured constraint points in place: how much of an AI agent's output is checked by deterministic, automated checks rather than left to human judgment.",
        "gaps_ranked": gaps,
        "scoring_rules": "Each area scores 0-3 from fixed checks (see checks[].points). Overall = round(100 * points / max points), excluding areas marked not measured. Grades: A>=85, B>=70, C>=55, D>=40, F<40.",
    }
