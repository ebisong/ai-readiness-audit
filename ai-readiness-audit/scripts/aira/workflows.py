"""ai-readiness-audit helper: GitHub workflow parsing: triggers and run steps with their flags."""

import re

GH_TRIGGERS = {
    "push",
    "pull_request",
    "pull_request_target",
    "schedule",
    "workflow_dispatch",
    "workflow_call",
    "workflow_run",
    "merge_group",
    "release",
    "issues",
    "issue_comment",
    "pull_request_review",
    "pull_request_review_comment",
    "check_suite",
    "create",
    "delete",
    "deployment",
    "fork",
    "watch",
    "repository_dispatch",
    "status",
    "milestone",
    "label",
}


def workflow_triggers(text):
    lines = text.splitlines()
    trig = set()
    for i, ln in enumerate(lines):
        m = re.match(r"^(['\"]?)on\1\s*:\s*(.*)$", ln)
        if not m:
            continue
        rest = m.group(2).split("#")[0].strip()
        if rest:
            trig.update(t for t in re.findall(r"[a-z_]+", rest) if t in GH_TRIGGERS)
            break
        child_indent = None
        for l2 in lines[i + 1 :]:
            if not l2.strip() or l2.strip().startswith("#"):
                continue
            ind = len(l2) - len(l2.lstrip())
            if ind == 0:
                break
            if child_indent is None:
                child_indent = ind
            if ind != child_indent:
                continue
            mm = re.match(r"^\s*(?:-\s*)?['\"]?([a-z_]+)['\"]?\s*:?\s*$", l2) or re.match(r"^\s*([a-z_]+)\s*:", l2)
            if mm and mm.group(1) in GH_TRIGGERS:
                trig.add(mm.group(1))
        break
    return sorted(trig)


def workflow_steps(path, text):
    """Parse GitHub workflow run steps with their job, name, run text and allow-failure flags."""
    lines = text.splitlines()
    n = len(lines)

    def indent_of(l):
        return len(l) - len(l.lstrip())

    # locate jobs:
    jobs_start = None
    for i, ln in enumerate(lines):
        if re.match(r"^jobs\s*:", ln):
            jobs_start = i
            break
    if jobs_start is None:
        return []
    steps = []
    job = None
    job_indent = None
    i = jobs_start + 1
    while i < n:
        ln = lines[i]
        st = ln.strip()
        ind = indent_of(ln)
        if st and ind == 0 and not st.startswith("#"):
            break
        if not st or st.startswith("#"):
            i += 1
            continue
        mj = re.match(r"^\s*([A-Za-z0-9_\-]+)\s*:\s*$", ln)
        if mj and (job_indent is None or ind == job_indent):
            job_indent = ind
            job = mj.group(1)
            i += 1
            continue
        if re.match(r"^\s*steps\s*:", ln):
            steps_indent = ind
            i += 1
            cur = None
            item_indent = None
            while i < n:
                l2 = lines[i]
                s2 = l2.strip()
                i2 = indent_of(l2)
                # YAML allows the list items to sit at the same indent as "steps:".
                ended = i2 < steps_indent or (i2 == steps_indent and not s2.startswith("- "))
                if s2 and not s2.startswith("#") and ended:
                    break
                is_item = bool(re.match(r"^\s*-\s+", l2)) and (item_indent is None or i2 == item_indent)
                if is_item:
                    item_indent = i2
                    if cur:
                        steps.append(cur)
                    cur = {
                        "file": path,
                        "line": i + 1,
                        "job": job,
                        "name": "",
                        "run": "",
                        "continue_on_error": False,
                        "allow_failure": False,
                        "flag_line": None,
                        "_lines": [],
                        "_item_indent": i2,
                    }
                if cur is not None:
                    cur["_lines"].append((i + 1, l2))
                i += 1
            if cur:
                steps.append(cur)
            continue
        i += 1

    out = []
    for s in steps:
        body = s.pop("_lines")
        base = s.pop("_item_indent")
        k = 0
        while k < len(body):
            lineno, l = body[k]
            content = re.sub(r"^\s*(-\s+)?", "", l)
            mk = re.match(r"^(name|run|continue-on-error|allow_failure)\s*:\s*(.*)$", content)
            if mk:
                key, val = mk.group(1), mk.group(2).strip()
                if key == "name" and not s["name"]:
                    s["name"] = val.strip("'\"")
                elif key == "continue-on-error" and val.lower().startswith("true"):
                    s["continue_on_error"] = True
                    s["flag_line"] = lineno
                elif key == "allow_failure" and val.lower().startswith("true"):
                    s["allow_failure"] = True
                    s["flag_line"] = lineno
                elif key == "run":
                    if val in ("|", ">", "|-", ">-", "|+", ">+"):
                        block = []
                        k2 = k + 1
                        while k2 < len(body):
                            ln2 = body[k2][1]
                            if ln2.strip() and indent_of(ln2) <= base + 1:
                                break
                            block.append(ln2.strip())
                            k2 += 1
                        s["run"] = "\n".join(block).strip()
                        k = k2
                        continue
                    s["run"] = val
            k += 1
        if s["run"] or s["continue_on_error"] or s["allow_failure"]:
            out.append(s)
    return out
