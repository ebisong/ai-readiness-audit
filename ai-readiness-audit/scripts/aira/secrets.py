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


SAFE_ENV_RE = re.compile(r"\.env((\..+)?\.(example|sample|template)|\.(defaults?|test|ci))$", re.I)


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
    r"(?i)(example|sample|placeholder|dummy|change[_\-]?(me|this)|your[_\-]|xxxx|<[^>]+>|\$\{|\{\{|process\.env|os\.environ|test|fake|redacted|\*\*\*)"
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


DOC_EXT = {".md", ".mdx", ".rst", ".txt", ".adoc"}


MAX_FINDINGS = 200


ENV_LINE_RE = re.compile(r"(?m)^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*['\"]?([^\s'\"#]{8,})")


PRIVATE_NAME_RE = re.compile(r"(?i)secret|passw|passphrase|(^|_)pass$|_pwd$|token|private|credential|api_?key|access_?key")


URL_PASSWORD_RE = re.compile(r"://([^/\s:@]*):([^/\s@]+)@([^/\s:?]+)")


TEXT_SECRET_FILE_RE = re.compile(r"(?i)(^|/)secrets?\.(ya?ml|json|toml)$")


# The assignment a match sits in, such as VITE_MAPS_KEY = "...".
ASSIGNED_NAME_RE = re.compile(r"([A-Za-z_]\w*)['\"]?\s*[:=]\s*['\"]?$")


# These prefixes mark values that are shipped to the browser, so they are public by design.
PUBLIC_NAME_RE = re.compile(r"(?i)^(VITE|NEXT_PUBLIC|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|PUBLIC|GATSBY)_|publishable")


SAMPLE_PATH_RE = re.compile(r"(?i)(^|/|[._\-])(examples?|samples?|fixtures?|demo|testdata)([._\-]|/|$)")


def _url_holds_password(value):
    """A URL with a user and password for another machine. Local databases use made-up passwords."""
    m = URL_PASSWORD_RE.search(value)
    return bool(m) and m.group(1) != m.group(2) and "." in m.group(3) and not m.group(3).startswith("127.")


def _holds_literal_value(text):
    """Whether a YAML, JSON or TOML secret file has a value of its own, not only templates and placeholders."""
    text = re.sub(r"(?s)\{\{(?:(?!\{\{).)*?\}\}|\$\{[^}\n]{0,200}\}", "changeme", text)
    parts = []
    for doc in re.split(r"(?m)^---.*$", text):
        if re.search(r"(?m)^kind:\s*['\"]?Secret['\"]?[ \t]*(?:#.*)?$", doc):
            # In a Kubernetes Secret only these two blocks hold values.
            doc = "\n".join(re.findall(r"(?ms)^(?:data|stringData):(.*?)(?=^[A-Za-z]\w*:|\Z)", doc))
        parts.append(doc)
    for piece in re.split(r"[\n,{}]", "\n".join(parts)):
        piece = re.sub(r"(^|\s)#.*$", "", piece).strip()
        if re.match(r"^\[+[\w.\-]+\]+$", piece):
            continue
        value = re.sub(r"^(?:-\s+)?(?:(?:\"[^\"]*\"|'[^']*')\s*[:=]|[\w.\-/]+\s*(?::(?=\s|$)|=))", "", piece).strip(" \t'\"[]|>-")
        if value and value.lower() not in ("true", "false", "null", "~") and not PLACEHOLDER_RE.search(value):
            return True
    return False


def _looks_private(path, text):
    """Whether a sensitive file seems to hold a private value. Only names and shapes are used, and no value is kept."""
    if SAMPLE_PATH_RE.search(path):
        return False
    if re.search(r"(?i)(^|/)\.env", path):
        return any(
            (PRIVATE_NAME_RE.search(name) or _url_holds_password(value)) and not PUBLIC_NAME_RE.search(name) and not PLACEHOLDER_RE.search(value)
            for name, value in ENV_LINE_RE.findall(text or "")
        )
    if path.lower().endswith(".pem"):
        return "PRIVATE KEY" in (text or "")
    if TEXT_SECRET_FILE_RE.search(path) and text is not None:
        return _holds_literal_value(text)
    return True


def _public_or_placeholder(kind, line, match):
    if PLACEHOLDER_RE.search(match.group(0)):
        return True
    # Google keys are often made for the browser. The other formats are never public by design.
    name = ASSIGNED_NAME_RE.search(line[: match.start()])
    return kind == "Google API key" and bool(name and PUBLIC_NAME_RE.search(name.group(1)))


def _finding(path, line, kind, private=True):
    """A known key format or private file in product code is likely; tests, docs, samples and loose matches need a look."""
    in_test = is_test(path)
    weak = not private or in_test or SAMPLE_PATH_RE.search(path) or ext(path) in DOC_EXT or kind == "Generic assigned secret"
    return {"path": path, "line": line, "kind": kind, "in_test_file": in_test, "confidence": "review" if weak else "likely"}


def _matches(path, line):
    for kind, rx in SECRET_PATTERNS:
        for m in rx.finditer(line):
            if kind == "Generic assigned secret" and PLACEHOLDER_RE.search(m.group(2)):
                continue
            if kind == "Private key block" and is_test(path) and "TEST" in line.upper():
                continue
            yield kind, m


def scan_secrets(repo, files):
    findings = []
    for f in files:
        if os.path.islink(os.path.join(repo, f)):
            continue
        base = os.path.basename(f)
        if SECRET_FILE_RE.search(f) and not SAFE_ENV_RE.search(base) and not is_test(f):
            findings.append(_finding(f, None, "sensitive file committed", _looks_private(f, read_text(repo, f))))
        if ext(f) in SECRET_SCAN_SKIP_EXT or base.endswith(".lock") or GENERATED_RE.search(f):
            continue
        text = read_text(repo, f)
        if text is None:
            continue
        for i, ln in enumerate(text.splitlines(), 1):
            if len(ln) > 2000:
                continue
            hits = [_finding(f, i, kind, not _public_or_placeholder(kind, ln, m)) for kind, m in _matches(f, ln)]
            if hits:
                # One finding per line: a real key wins over an example or a public key next to it.
                findings.append(next((h for h in hits if h["confidence"] == "likely"), hits[0]))
    findings.sort(key=lambda h: (h["confidence"] != "likely", h["in_test_file"]))
    return findings[:MAX_FINDINGS]
