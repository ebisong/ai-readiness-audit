"""ai-readiness-audit helper: split shell text into commands, respecting quotes, comments and here-documents."""

import re

EXPRESSION_RE = re.compile(r"\$\{\{((?:(?!\$\{\{).)*?)\}\}", re.S)
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
# No command a person wrote has more words. The limit keeps later checks fast on hostile input.
MAX_WORDS = 500
SEPARATORS = "\n;|&()"


def _drop_heredoc_bodies(text):
    out, end = [], None
    for line in text.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = HEREDOC_RE.search(line)
        end = m.group(2) if m else None
    return "\n".join(out)


def split_commands(text):
    """Each command as a list of words, quotes removed. Comments and here-document bodies are left out."""
    # A CI expression such as ${{ matrix.command }} is one word to the shell.
    text = EXPRESSION_RE.sub(lambda m: re.sub(r"[^\w.\-]", "", m.group(1)), text)
    text = _drop_heredoc_bodies(re.sub(r"\\\r?\n", " ", text))
    commands, words, word = [], [], None
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"":
            end = i + 1
            while end < n and text[end] != c:
                end += 2 if c == '"' and text[end] == "\\" else 1
            if end < n:
                inner = text[i + 1 : end]
                word = (word or "") + (re.sub(r'\\(["\\$`])', r"\1", inner) if c == '"' else inner)
                i = end + 1
                continue
        if c == "#" and word is None:
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c.isspace() or c in SEPARATORS:
            if word is not None:
                words.append(word)
                word = None
            if c in SEPARATORS and words:
                commands.append(words[:MAX_WORDS])
                words = []
        elif c == "\\" and i + 1 < n:
            word = (word or "") + text[i + 1]
            i += 1
        else:
            word = (word or "") + c
        i += 1
    if word is not None:
        words.append(word)
    return commands + [words[:MAX_WORDS]] if words else commands
