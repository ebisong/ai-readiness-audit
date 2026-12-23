"""ai-readiness-audit helper: split shell text into commands, respecting quotes, comments and here-documents."""

import re

EXPRESSION_RE = re.compile(r"\$\{\{((?:(?!\$\{\{).)*?)\}\}", re.S)
HEREDOC_RE = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_]\w*)\2")
# No command a person wrote has more words. The limit keeps later checks fast on hostile input.
MAX_WORDS = 500
SEPARATORS = "\n;|&()"


def _after_heredoc(text, i, tabs, end):
    """The index after a here-document body that starts at i. Like a shell, an unclosed one runs to the end."""
    m = re.compile(r"^%s%s$" % ("\t*" if tabs else "", re.escape(end)), re.M).search(text, i)
    return m.end() if m else len(text)


def split_commands(text):
    """Each command as a list of words, quotes removed. Comments and here-document bodies are left out."""
    # A CI expression such as ${{ matrix.command }} is one word to the shell.
    text = EXPRESSION_RE.sub(lambda m: re.sub(r"[^\w.\-]", "", m.group(1)), text)
    text = re.sub(r"\\\r?\n", " ", text)
    # A word is kept as pieces and joined once, so a very long one stays fast.
    commands, words, word, heredocs = [], [], [], []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"":
            end = i + 1
            while end < n and text[end] != c:
                end += 2 if c == '"' and text[end] == "\\" else 1
            if end < n:
                inner = text[i + 1 : end]
                word.append(re.sub(r'\\(["\\$`])', r"\1", inner) if c == '"' else inner)
                i = end + 1
                continue
        if c == "#" and not word:
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("<<", i):
            m = None if text.startswith("<<<", i) else HEREDOC_RE.match(text, i)
            if m:
                heredocs.append((m.group(1), m.group(3)))
            i = m.end() if m else i + 3
            continue
        if c.isspace() or c in SEPARATORS:
            if word:
                words.append("".join(word))
                word = []
            if c in SEPARATORS and words:
                commands.append(words[:MAX_WORDS])
                words = []
            if c == "\n" and heredocs:
                for tabs, end in heredocs:
                    i = _after_heredoc(text, i + 1, tabs, end)
                heredocs = []
                continue
        elif c == "\\" and i + 1 < n:
            word.append(text[i + 1])
            i += 1
        else:
            word.append(c)
        i += 1
    if word:
        words.append("".join(word))
    return commands + [words[:MAX_WORDS]] if words else commands
