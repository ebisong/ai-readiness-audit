"""ai-readiness-audit helper: secrets."""

import os
import re

from .common import GENERATED_RE, ext, is_test, read_text

# ---------------------------------------------------------------- secrets
SECRET_FILE_RE = re.compile(
    r"(^|/)(\.env(\..+)?|.*\.pem|.*\.p12|.*\.pfx|id_rsa|id_dsa|id_ecdsa|id_ed25519|"
    r"credentials(\.json)?|service[-_]account.*\.json|.*\.keystore|secrets?\.(ya?ml|json|toml))$",
    re.IGNORECASE,
)


SAFE_ENV_RE = re.compile(r"\.env\.(example|sample|template|defaults?|test|ci)$", re.I)


SECRET_PATTERNS = [
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe live secret key", re.compile(r"\bsk_live_[0-9a-zA-Z]{16,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[0-9A-Za-z]{36,}|github_pat_[0-9A-Za-z_]{30,})\b")),
    ("Private key block", re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("OpenAI/Anthropic-style key", re.compile(r"(?<![A-Za-z0-9_\-])sk-(ant-)?[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9_\-])")),
    (
        "Generic assigned secret",
        re.compile(r"(?i)\b(password|passwd|secret|api[_\-]?key|access[_\-]?token|auth[_\-]?token)\b\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]"),
    ),
]


PLACEHOLDER_RE = re.compile(
    r"(?i)(example|sample|placeholder|dummy|changeme|your[_\-]|xxxx|<[^>]+>|\$\{|\{\{|process\.env|os\.environ|test|fake|redacted|\*\*\*)"
)


SECRET_SCAN_SKIP_EXT = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".pdf",
    ".zip",
    ".lock",
    ".svg",
    ".map",
}


def scan_secrets(repo, files):
    findings = []
    for f in files:
        base = os.path.basename(f)
        if SECRET_FILE_RE.search(f) and not SAFE_ENV_RE.search(base) and not is_test(f):
            findings.append({"path": f, "line": None, "kind": "sensitive file committed", "in_test_file": False})
        if ext(f) in SECRET_SCAN_SKIP_EXT or base.endswith(".lock") or GENERATED_RE.search(f):
            continue
        text = read_text(repo, f)
        if text is None:
            continue
        for i, ln in enumerate(text.splitlines(), 1):
            if len(ln) > 2000:
                continue
            for kind, rx in SECRET_PATTERNS:
                m = rx.search(ln)
                if not m:
                    continue
                if kind == "Generic assigned secret" and PLACEHOLDER_RE.search(m.group(2)):
                    continue
                if kind == "Private key block" and is_test(f) and "TEST" in ln.upper():
                    continue
                findings.append({"path": f, "line": i, "kind": kind, "in_test_file": is_test(f)})
                break
        if len(findings) > 200:
            break
    return findings[:200]
