"""ai-readiness-audit helper: the method rubric (12 areas), headline questions and ranked gaps."""

from .checks import build_area
from .fixes import fix_plan
from .risks import top_risks


def score_method(d, base):
    """Rebuild the rubric around the harness method. Guidance and enforcement are scored separately."""
    M = d["method"]
    H = M["agent_harness"]
    E = M["environment"]
    B = M["boundary_policy"]
    EN = M["enforcement"]
    GP = M["guard_proof"]
    CS = M["context_size"]
    old = {a["key"]: a for a in base["areas"]}
    areas = []

    def area(key, name, kind, checks, gaps, not_measured=None):
        a = build_area(key, name, checks, gaps, kind=kind)
        if not_measured:
            a["not_measured"] = not_measured
        areas.append(a)

    # 1. Agent harness and worker briefs (GUIDANCE)
    has_instr = bool(H["instruction_files"])
    roles = set(H["roles_by_file_name"]) | set(H["roles_named_in_instructions_or_briefs"])
    has_roles = bool(H["subagent_definitions"] or H["role_or_brief_files"])
    ai_old = old["agent_instructions"]
    cmds_named = any(c["met"] for c in ai_old["checks"] if c["evidence"].startswith("commands referenced"))
    area(
        "agent_harness",
        "Agent harness and worker briefs (guidance)",
        "guidance",
        [
            (1, has_instr, "agent instruction files: %s" % (", ".join(H["instruction_files"]) or "none found")),
            (
                1,
                has_roles,
                "subagent/role/brief files: %s" % (", ".join((H["subagent_definitions"] + H["role_or_brief_files"])[:10]) or "none found"),
            ),
            (1, len(roles) >= 2, "agent roles identified: %s" % (", ".join(sorted(roles)) or "none")),
            (1, cmds_named, "instructions name check commands: %s" % cmds_named),
        ],
        [
            (
                has_instr,
                "The agent gets no repo-specific instructions, so it guesses the commands, conventions and limits.",
            ),
            (
                has_roles,
                "There are no per-role briefs or subagent definitions, so each agent role has no written job description.",
            ),
            (
                len(roles) >= 2,
                "Fewer than two distinct agent roles are defined, so responsibilities like planning, building and reviewing aren't separated in writing.",
            ),
            (cmds_named, "The instructions don't name the commands the agent should run to check its work."),
        ],
    )
    if d["agent_constraints"]["agent_instructions"]["commands_missing_in_repo"]:
        areas[-1]["score"] = min(areas[-1]["score"], 2)
        areas[-1]["cap_note"] = "Capped at 2 because instructions name commands that don't exist in the repo: " + ", ".join(
            c["command"] for c in d["agent_constraints"]["agent_instructions"]["commands_missing_in_repo"]
        )
    areas[-1]["note"] = "Guidance only. Instructions guide decisions but do not enforce them, so this area never counts as a check."

    # 2. Boundary policy in ADRs (GUIDANCE / recorded intent)
    has_adr = B["adr_count"] > 0
    badr = bool(B["boundary_related_adrs"])
    topics = set(B["boundary_topics_covered"])
    detail = bool(topics & {"ports", "adapters", "dependency_injection", "dependency_direction", "consumer_owned", "capabilities"})
    area(
        "boundary_policy",
        "Boundary policy recorded in ADRs",
        "guidance",
        [
            (1, has_adr, "ADR files: %d %s" % (B["adr_count"], (", ".join(B["adr_files"][:6])) if has_adr else "")),
            (1, badr, "ADRs touching boundaries: %s" % (", ".join(B["boundary_related_adrs"][:6]) or "none found")),
            (
                1,
                detail,
                "boundary topics in ADRs (ports, adapters, injection, direction, capabilities): %s" % (", ".join(sorted(topics)) or "none"),
            ),
        ],
        [
            (has_adr, "Architecture decisions aren't recorded, so the agent can undo them without knowing."),
            (
                badr,
                "No ADR records the boundary policy, so nothing written tells the agent which dependency directions are allowed.",
            ),
            (detail, "No ADR describes ports, adapters, dependency injection or permitted dependency directions."),
        ],
        ["Whether the recorded boundary policy is sound (needs human review)."],
    )

    # 3. Deterministic architecture enforcement (ENFORCEMENT)
    traced_sources = sorted(set(c["source"] for grp in EN.get("traced_checks", {}).values() for r in grp for c in r["check_sources"]))
    tools = bool(EN["boundary_tool_configs"] or EN["architecture_check_commands"] or EN["architecture_check_scripts"] or traced_sources)
    contract = bool(EN["contract_test_files"] or EN["contract_tests_comparing_real_and_fake"])
    area(
        "architecture_enforcement",
        "Deterministic architecture enforcement",
        "enforcement",
        [
            (
                1,
                tools,
                "boundary/architecture check configs, commands or scripts: %s"
                % (", ".join(EN["boundary_tool_configs"] + list(EN["architecture_check_commands"]) + EN["architecture_check_scripts"]) or "none found"),
            ),
            (
                1,
                tools and EN["architecture_check_runs_in_ci"],
                "architecture check runs in CI: %s" % EN["architecture_check_runs_in_ci"],
            ),
            (
                1,
                tools and EN["architecture_check_runs_in_local_or_agent_gate"],
                "architecture check runs in a local or agent gate: %s" % EN["architecture_check_runs_in_local_or_agent_gate"],
            ),
            (
                1,
                contract,
                "contract test signals: %s" % (", ".join((EN["contract_test_files"] + EN["contract_tests_comparing_real_and_fake"])[:6]) or "none found"),
            ),
        ],
        [
            (
                tools,
                "The agent can add imports across subsystem boundaries, or reach storage or production adapters indirectly, and nothing catches it.",
            ),
            (
                tools and EN["architecture_check_runs_in_ci"],
                "No architecture check runs in CI, so boundary breaks can merge if reviewers miss them.",
            ),
            (
                tools and EN["architecture_check_runs_in_local_or_agent_gate"],
                "No local or agent gate runs the architecture check, so the agent doesn't get fast boundary feedback.",
            ),
            (
                contract,
                "No contract tests were found, so a fake adapter can drift from the real one without anything catching it.",
            ),
        ],
        EN["not_measured"],
    )

    # 4. Proof the guard works
    proof = bool(GP["tests_of_checks"])
    planted = bool(GP["planted_violation_fixtures"])
    area(
        "guard_proof",
        "Proof the guard works (tests of the checks)",
        "enforcement",
        [
            (2, proof, "tests of the architecture checks: %s" % (", ".join(GP["tests_of_checks"][:6]) or "none found")),
            (
                1,
                planted,
                "planted-violation fixtures: %s" % (", ".join(GP["planted_violation_fixtures"][:6]) or "none found"),
            ),
        ],
        [
            (
                proof,
                "Nothing tests the checks themselves, so a guard that silently stopped working would go unnoticed.",
            ),
            (
                planted,
                "No planted violations were found, so there is no evidence the guard fails on a forbidden import, a re-export bypass or a fake that breaks its contract.",
            ),
        ],
        [GP["note"]],
    )

    # 5-7 carried over
    for k, kind in (("tests", "enforcement"), ("static_checks", "enforcement"), ("gates", "enforcement")):
        a = dict(old[k])
        a["kind"] = kind
        areas.append(a)

    # 8. Code hygiene guards (ENFORCEMENT): does something stop an agent adding dead code, unused deps, copies or complexity?
    HY = d["agent_constraints"]["code_hygiene"]
    any_tool = bool(HY["tools_configured"] or HY["in_pr_ci"] or HY["in_hooks"])
    in_ci = bool(HY["in_pr_ci"])
    in_hook = bool(HY["in_hooks"])
    cats = HY["categories_gated"]
    soft = ["%s:%s" % (c["ci_file"], c["line"]) for c in HY["in_ci_but_allowed_to_fail"]]
    area(
        "code_hygiene_guards",
        "Code hygiene guards (dead code, unused dependencies, duplication, complexity)",
        "enforcement",
        [
            (1, any_tool, "hygiene tools configured: %s" % (", ".join(HY["tools_configured"]) or "none found")),
            (
                1,
                in_ci,
                "hygiene tools in a pull-request CI gate that fails the build: %s"
                % (
                    "; ".join(
                        "%s job %s step %s line %s (%s)" % (c["ci_file"], c["job"], c["step"], c["line"], ", ".join(c["tools"])) for c in HY["in_pr_ci"][:5]
                    )
                    or "none" + (" (allowed to fail: %s)" % ", ".join(soft) if soft else "")
                ),
            ),
            (
                1,
                in_hook,
                "hygiene tools in a git or agent hook: %s"
                % ("; ".join("%s (%s)" % (h["hook_file"], ", ".join(h["tools"])) for h in HY["in_hooks"][:5]) or "none"),
            ),
            (
                1,
                len(cats) >= 2,
                "categories gated (of dead code, unused dependencies, duplication, complexity): %s" % (", ".join(cats) or "none"),
            ),
        ],
        [
            (
                any_tool,
                "No dead-code, unused-dependency, duplication or complexity tool is set up, so an agent can leave unused code and copies behind and nothing notices.",
            ),
            (
                in_ci,
                "No hygiene check fails a pull request, so dead code, unused packages or overly complex functions from an agent can merge.",
            ),
            (
                in_hook,
                "No local or agent hook runs a hygiene check, so the agent gets no fast feedback before it finishes.",
            ),
            (
                len(cats) >= 2,
                "Fewer than two kinds of hygiene problem are gated, so the others can grow with every agent change.",
            ),
        ],
        [
            HY["knip_run"]["status"]
            + ": knip counts"
            + (" " + str(HY["knip_run"].get("counts")) if HY["knip_run"].get("counts") else " (" + HY["knip_run"].get("reason", "") + ")")
        ],
    )

    # 9. Environment
    container = bool(E["compose_files"] or E["dockerfiles"] or E["devcontainer"])
    runner = bool(E["makefile_or_task_runner"] or E["setup_scripts"])
    envx = bool(E["env_example"])
    seeds_or_docs = bool(E["seed_data"] or E["readme_has_setup_section"] or E["tool_version_files"])
    area(
        "environment",
        "Development environment setup files",
        "environment",
        [
            (
                1,
                container,
                "compose/Dockerfile/devcontainer: %s" % (", ".join(E["compose_files"] + E["dockerfiles"] + E["devcontainer"]) or "none found"),
            ),
            (
                1,
                runner,
                "Makefile/task runner/setup scripts: %s" % (", ".join(E["makefile_or_task_runner"] + E["setup_scripts"][:5]) or "none found"),
            ),
            (1, envx, ".env.example: %s" % (", ".join(E["env_example"]) or "none found")),
            (
                1,
                seeds_or_docs,
                "seed data / setup docs / tool versions: %s"
                % (", ".join(E["seed_data"][:3] + E["tool_version_files"]) or ("README setup section" if E["readme_has_setup_section"] else "none found")),
            ),
        ],
        [
            (
                container,
                "No container or devcontainer setup, so an agent (or a new engineer) may not be able to start the app the same way every time.",
            ),
            (runner, "No Makefile, task runner or setup script gives one command to set up or start the app."),
            (envx, "No .env.example, so required configuration is undocumented and hard to reproduce."),
            (
                seeds_or_docs,
                "No seed data, setup notes or pinned tool versions to make a local environment reproducible.",
            ),
        ],
        [E["note"]],
    )

    # 10. Context size
    n = CS["product_source_files"]
    s300 = CS["share_files_over_300_lines"]
    s500 = CS["share_files_over_500_lines"]
    med = CS["lines_per_file"]["median"]
    depth = CS["max_folder_depth"]
    area(
        "context_size",
        "Context reduction: file-size budgets and folder structure",
        "context",
        [
            (1, n > 0 and med is not None and med <= 150, "median lines per product source file: %s" % med),
            (
                1,
                s300 is not None and s300 <= 0.10,
                "share of files over 300 lines: %s (%d files)" % (s300, CS["files_over_300_lines"]),
            ),
            (
                1,
                s500 is not None and s500 <= 0.02,
                "share of files over 500 lines: %s (%d files)" % (s500, CS["files_over_500_lines"]),
            ),
            (1, depth <= 8, "max folder depth: %s, folders: %s" % (depth, CS["folders_total"])),
        ],
        [
            (
                n > 0 and med is not None and med <= 150,
                "Typical files are long, so the agent has to read more context for each change.",
            ),
            (
                s300 is not None and s300 <= 0.10,
                "Many files exceed the 300-line soft budget, which makes the agent's working context larger.",
            ),
            (
                s500 is not None and s500 <= 0.02,
                "Some files exceed the 500-line hard budget, so a single file can crowd the agent's context.",
            ),
            (depth <= 8, "Folders are nested very deeply, which makes the codebase harder for an agent to navigate."),
        ],
    )
    areas[-1]["note"] = CS["note"] + " Budgets: 300 lines soft, 500 lines hard (defaults chosen for this audit)."

    for k in ("specs_decisions", "change_review"):
        a = dict(old[k])
        a["kind"] = "guidance" if k == "specs_decisions" else "process"
        areas.append(a)

    # headline questions
    role_signal = has_roles or len(roles) >= 2
    has_tests = d["tests"]["test_files"] > 0
    if has_tests and has_instr and role_signal and (cmds_named or bool(d["agent_constraints"]["agent_instructions"]["mentions_tests_must_pass"])):
        q1 = "yes"
    elif has_instr or role_signal:
        q1 = "partial"
    else:
        q1 = "no"
    env_count = sum([container, runner, envx, seeds_or_docs])
    # The audit never starts the app, so setup files alone can't earn a "yes".
    q2 = "not tested" if env_count >= 3 else "partial" if env_count >= 1 else "no"
    ci = d["agent_constraints"]["ci_gates"]
    q3 = "partial" if ci["ci_files"] else "no"
    headline = [
        {
            "question": "Do you have an agent system or harness where each agent knows its job and can check its own work?",
            "answer": q1,
            "evidence": {
                "instruction_files": H["instruction_files"],
                "role_or_brief_files": H["role_or_brief_files"],
                "subagent_definitions": H["subagent_definitions"],
                "roles": sorted(roles),
                "instructions_name_check_commands": cmds_named,
            },
        },
        {
            "question": "Can you spin up the application in an environment?",
            "answer": q2,
            "evidence": {
                k: E[k]
                for k in (
                    "compose_files",
                    "dockerfiles",
                    "devcontainer",
                    "makefile_or_task_runner",
                    "setup_scripts",
                    "seed_data",
                    "env_example",
                    "tool_version_files",
                )
            },
        },
        {
            "question": "Do you have CI?",
            "answer": q3,
            "evidence": {"ci_files": ci["ci_files"], "runs_on_pull_request": ci["runs_on_pull_request"]},
            "merge_gating": "not measured",
            "note": "Whether CI is required to pass before merge is a repository setting that isn't stored in the code, so 'yes' is not given from repo files alone."
            if ci["ci_files"]
            else "No CI configuration found.",
        },
    ]

    scored = [a for a in areas if a["score"] is not None]
    total = sum(a["score"] for a in scored)
    max_total = 3 * len(scored)
    pct = int(round(100.0 * total / max_total)) if max_total else None
    grade = None if pct is None else ("A" if pct >= 85 else "B" if pct >= 70 else "C" if pct >= 55 else "D" if pct >= 40 else "F")
    grade_cap = None
    if not has_tests and d["tests"]["source_code_files"] and grade in ("A", "B", "C"):
        grade = "D"
        grade_cap = "Grade capped at D because there are no automated tests."
    enf = [a for a in scored if a["kind"] == "enforcement"]
    enf_pct = int(round(100.0 * sum(a["score"] for a in enf) / (3 * len(enf)))) if enf else None
    gaps = []
    order = {"enforcement": 0, "environment": 1, "guidance": 2, "process": 3, "context": 4}
    for a in sorted(scored, key=lambda a: (order.get(a["kind"], 9), a["score"])):
        for fc in a["failed_checks"]:
            gaps.append({"area": a["name"], "area_key": a["key"], "kind": a["kind"], "check_id": fc["id"], "gap": fc["gap"]})
    risks = top_risks(d, areas)
    # The fix plan starts with the top risks, so the two parts of the report agree.
    first = [r["evidence_check_id"] for r in risks]
    gaps.sort(key=lambda g: first.index(g["check_id"]) if g["check_id"] in first else len(first))
    return {
        "headline_questions": headline,
        "areas": areas,
        "total_points": total,
        "max_points": max_total,
        "overall_score_out_of_100": pct,
        "grade": grade,
        "grade_cap_reason": grade_cap,
        "enforcement_score_out_of_100": enf_pct,
        "areas_not_measured": [a["name"] for a in areas if a["score"] is None],
        "machine_verified_summary": "The overall score is the share of measured points in place. The enforcement score counts only deterministic checks (architecture enforcement, proof the guard works, tests, static checks, code hygiene guards, hooks and CI gates). Guidance areas (agent briefs, ADRs, specs) are reported separately and never count as enforcement.",
        "gaps_ranked": gaps,
        "top_risks": risks,
        "fix_plan": fix_plan(gaps, d),
        "scoring_rules": "Each area scores 0-3 from fixed checks (checks[].points), capped at 3. Overall = round(100 * points / max points), excluding areas marked not measured. Grades: A>=85, B>=70, C>=55, D>=40, F<40. With no automated tests the grade is at most D. Headline answers: yes / partial / not tested / no.",
    }
