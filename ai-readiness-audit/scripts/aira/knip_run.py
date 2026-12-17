"""ai-readiness-audit helper: optional, opt-in knip run (only with the user's permission)."""

import json
import os
import shutil
import subprocess


def run_knip(repo, timeout=180):
    """Optional, opt-in: run a locally installed knip read-only. Never installs anything (npx --no-install)."""

    if not os.path.exists(os.path.join(repo, "package.json")):
        return {"status": "not measured", "reason": "no package.json"}
    if not shutil.which("npx"):
        return {"status": "not measured", "reason": "npx not available"}
    try:
        p = subprocess.run(
            ["npx", "--no-install", "knip", "--reporter", "json", "--no-progress", "--no-exit-code"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(os.environ, CI="1"),
        )
    except (OSError, subprocess.SubprocessError) as e:
        return {"status": "not measured", "reason": type(e).__name__}
    try:
        j = json.loads(p.stdout)
    except ValueError:
        return {
            "status": "not measured",
            "reason": "knip is not installed locally or did not produce JSON (exit %d)" % p.returncode,
        }
    counts = {"unused_files": len(j.get("files") or [])}
    for issue in j.get("issues") or []:
        for k, v in issue.items():
            if isinstance(v, list) and k != "files":
                counts[k] = counts.get(k, 0) + len(v)
    return {"status": "measured", "counts": dict(sorted(counts.items()))}
