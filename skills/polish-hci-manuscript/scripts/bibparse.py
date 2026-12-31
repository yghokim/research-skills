"""Small, dependency-free BibTeX reader shared by the other scripts.

It is brace-aware (nested braces such as {\\c{c}} are fine), accepts field
names in any case, and keeps the character offsets of every field so that
scripts can rewrite a single field without touching the rest of the file.
"""

import os
import re
import unicodedata

__all__ = [
    "BibEntry", "parse_bib", "parse_bib_files", "split_names", "parse_name",
    "latex_to_unicode", "norm_text", "find_project", "find_cited_keys",
]


class BibEntry:
    def __init__(self, etype, key, path, line, start, end):
        self.type = etype.lower()
        self.key = key
        self.path = path
        self.line = line
        self.start = start
        self.end = end
        # name -> dict(raw=str, kind='brace'|'quote'|'bare', start=int, end=int, line=int)
        self.fields = {}
        self.macros_used = []

    def get(self, name, default=""):
        f = self.fields.get(name.lower())
        return f["raw"] if f else default

    def where(self):
        return "%s:%d" % (self.path, self.line)

    def __repr__(self):
        return "<BibEntry %s %s %s>" % (self.type, self.key, self.where())


def _line_of(text, pos, _cache={}):
    return text.count("\n", 0, pos) + 1


def _skip_ws(text, i):
    n = len(text)
    while i < n and text[i].isspace():
        i += 1
    return i


def _read_braced(text, i):
    """text[i] == '{'. Returns (content, index after closing brace)."""
    depth = 0
    j = i
    n = len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced braces starting at offset %d" % i)


def _read_quoted(text, i):
    """text[i] == '"'. Quotes inside braces do not terminate the value."""
    depth = 0
    j = i + 1
    n = len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == '"' and depth == 0:
            return text[i + 1:j], j + 1
        j += 1
    raise ValueError("unterminated quoted value at offset %d" % i)


_IDENT = re.compile(r"[^\s,={}()#\"]+")


def _read_value(text, i, strings, macros_used):
    """Reads a (possibly #-concatenated) value. Returns (raw, kind, end)."""
    parts = []
    kind = None
    while True:
        i = _skip_ws(text, i)
        c = text[i] if i < len(text) else ""
        if c == "{":
            v, i = _read_braced(text, i)
            parts.append(v)
            kind = kind or "brace"
        elif c == '"':
            v, i = _read_quoted(text, i)
            parts.append(v)
            kind = kind or "quote"
        else:
            m = _IDENT.match(text, i)
            if not m:
                raise ValueError("cannot read value at offset %d" % i)
            tok = m.group(0)
            i = m.end()
            if tok.isdigit():
                parts.append(tok)
            else:
                macros_used.append(tok.lower())
                parts.append(strings.get(tok.lower(), "<<undefined macro %s>>" % tok))
            kind = kind or "bare"
        j = _skip_ws(text, i)
        if j < len(text) and text[j] == "#":
            i = j + 1
            continue
        return "".join(parts), kind, i


def parse_bib(path, strings=None):
    """Parses one .bib file. `strings` is a dict of @string macros defined so
    far (shared across files, in \\bibliography order) and is updated in place.
    Returns (entries, problems)."""
    if strings is None:
        strings = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    entries, problems = [], []
    i = 0
    n = len(text)
    while True:
        at = text.find("@", i)
        if at < 0:
            break
        m = re.compile(r"@\s*([A-Za-z]+)\s*([{(])").match(text, at)
        if not m:
            i = at + 1
            continue
        etype = m.group(1).lower()
        open_ch = m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        body_start = m.end()
        try:
            if etype == "comment":
                if open_ch == "{":
                    _, i = _read_braced(text, m.end() - 1)
                else:
                    i = text.find(")", body_start) + 1
                continue
            if etype == "preamble":
                _, i = _read_braced(text, m.end() - 1) if open_ch == "{" else (None, text.find(")", body_start) + 1)
                continue
            if etype == "string":
                j = _skip_ws(text, body_start)
                km = _IDENT.match(text, j)
                name = km.group(0).lower()
                j = _skip_ws(text, km.end())
                if text[j] != "=":
                    raise ValueError("bad @string")
                used = []
                val, _, j = _read_value(text, j + 1, strings, used)
                strings[name] = val
                j = _skip_ws(text, j)
                i = j + 1 if j < n and text[j] == close_ch else j
                continue
            # regular entry
            j = _skip_ws(text, body_start)
            km = re.compile(r"[^,\s]+").match(text, j)
            key = km.group(0)
            e = BibEntry(etype, key, path, _line_of(text, at), at, None)
            j = km.end()
            while True:
                j = _skip_ws(text, j)
                if j < n and text[j] == ",":
                    j += 1
                    j = _skip_ws(text, j)
                if j >= n:
                    raise ValueError("entry %s not closed" % key)
                if text[j] == close_ch:
                    j += 1
                    break
                fm = re.compile(r"([A-Za-z][\w\-:.+]*)\s*=").match(text, j)
                if not fm:
                    raise ValueError("cannot read field in %s near line %d" % (key, _line_of(text, j)))
                fname = fm.group(1).lower()
                vstart = _skip_ws(text, fm.end())
                raw, kind, j = _read_value(text, vstart, strings, e.macros_used)
                if fname in e.fields:
                    problems.append("%s:%d: %s has duplicate field '%s'" % (path, _line_of(text, fm.start()), key, fname))
                e.fields[fname] = {
                    "raw": raw, "kind": kind,
                    "start": vstart, "end": j,
                    "line": _line_of(text, fm.start()),
                }
            e.end = j
            entries.append(e)
            i = j
        except (ValueError, AttributeError, IndexError) as ex:
            problems.append("%s:%d: parse problem: %s" % (path, _line_of(text, at), ex))
            i = at + 1
    return entries, problems


def parse_bib_files(paths):
    """Parses several files in order, sharing @string definitions like BibTeX."""
    strings = {}
    entries, problems = [], []
    for p in paths:
        e, pr = parse_bib(p, strings)
        entries.extend(e)
        problems.extend(pr)
    return entries, problems, strings


# ---------------------------------------------------------------- names

def _split_top(s, sep_regex):
    """Splits s on sep_regex occurrences that are at brace depth 0."""
    out, depth, last = [], 0, 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif depth == 0:
            m = sep_regex.match(s, i)
            if m and m.end() > i:
                out.append(s[last:i])
                last = m.end()
                i = m.end()
                continue
        i += 1
    out.append(s[last:])
    return out


_AND = re.compile(r"\s+and\s+", re.I)
_COMMA = re.compile(r",")
_WS = re.compile(r"\s+")


def split_names(field):
    field = " ".join(field.split())
    if not field:
        return []
    return [x.strip() for x in _split_top(field, _AND) if x.strip()]


def _starts_lower(tok):
    t = re.sub(r"^[{\\]+[a-zA-Z]*\s*", "", tok) if tok.startswith("{\\") else tok.lstrip("{")
    for ch in t:
        if ch.isalpha():
            return ch.islower()
    return False


def parse_name(name):
    """Returns dict(first, von, last, jr, form) following BibTeX conventions."""
    parts = [p.strip() for p in _split_top(name, _COMMA)]
    if len(parts) == 1:
        toks = [t for t in _split_top(parts[0], _WS) if t]
        if len(toks) == 1:
            return {"first": "", "von": "", "last": toks[0], "jr": "", "form": "single"}
        # First von Last
        first, von, last = [], [], []
        idx = 0
        while idx < len(toks) - 1 and not _starts_lower(toks[idx]):
            first.append(toks[idx]); idx += 1
        rest = toks[idx:]
        # von = longest run ending with a lowercase token, excluding the last token
        last_lower = -1
        for k, t in enumerate(rest[:-1]):
            if _starts_lower(t):
                last_lower = k
        von = rest[:last_lower + 1]
        last = rest[last_lower + 1:]
        return {"first": " ".join(first), "von": " ".join(von), "last": " ".join(last), "jr": "", "form": "first-last"}
    vonlast = [t for t in _split_top(parts[0], _WS) if t]
    jr = parts[1] if len(parts) >= 3 else ""
    first = parts[-1]
    von = []
    while len(vonlast) > 1 and _starts_lower(vonlast[0]):
        von.append(vonlast.pop(0))
    return {"first": first, "von": " ".join(von), "last": " ".join(vonlast), "jr": jr, "form": "last-first"}


# ---------------------------------------------------------------- text normalisation

_ACCENTS = {
    '"': "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303",
    "=": "\u0304", ".": "\u0307", "c": "\u0327", "v": "\u030c", "u": "\u0306",
    "H": "\u030b", "k": "\u0328", "r": "\u030a",
}
_SPECIAL = {
    r"\ss": "ß", r"\o": "ø", r"\O": "Ø", r"\aa": "å", r"\AA": "Å", r"\ae": "æ",
    r"\AE": "Æ", r"\oe": "œ", r"\OE": "Œ", r"\l": "ł", r"\L": "Ł", r"\i": "ı",
    r"\&": "&", r"\%": "%", r"\$": "$", r"\#": "#", r"\_": "_",
}


def latex_to_unicode(s):
    def acc(m):
        return unicodedata.normalize("NFC", m.group(2) + _ACCENTS[m.group(1)])
    s = re.sub(r"\\([\"'`^~=.])\s*\{?\s*([A-Za-z])\s*\}?", acc, s)
    s = re.sub(r"\\([cvuHkr])\s*\{\s*([A-Za-z])\s*\}", acc, s)
    s = re.sub(r"\\([cvuHkr])\s+([A-Za-z])", acc, s)
    for k, v in _SPECIAL.items():
        s = re.sub(re.escape(k) + r"(?![A-Za-z])\s*", v, s)
    s = s.replace("---", "\u2014").replace("--", "\u2013").replace("~", " ")
    s = re.sub(r"\\[A-Za-z]+\s*", "", s)  # drop remaining commands such as \textit
    return s.replace("{", "").replace("}", "")


def norm_text(s):
    """Lower-case alphanumeric fingerprint used for fuzzy comparisons."""
    import html
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = latex_to_unicode(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------- project discovery

def _strip_comments(tex):
    return re.sub(r"(?<!\\)%.*", "", tex)


def find_project(path):
    """Given a directory or a .tex file, returns (main_tex, bib_paths, style)."""
    if os.path.isdir(path):
        cands = []
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if f.endswith(".tex"):
                    p = os.path.join(root, f)
                    with open(p, encoding="utf-8", errors="replace") as fh:
                        t = _strip_comments(fh.read())
                    if "\\documentclass" in t and re.search(r"\\(bibliography|addbibresource)\s*\{", t):
                        cands.append(p)
        if not cands:
            raise SystemExit("No .tex file with both \\documentclass and \\bibliography found under %s" % path)
        cands.sort(key=lambda p: (os.path.basename(p) != "main.tex", p.count(os.sep), p))
        main = cands[0]
    else:
        main = path
    base = os.path.dirname(os.path.abspath(main))
    with open(main, encoding="utf-8", errors="replace") as fh:
        t = _strip_comments(fh.read())
    bibs = []
    for m in re.finditer(r"\\bibliography\s*\{([^}]*)\}", t):
        for b in m.group(1).split(","):
            b = b.strip()
            if b:
                bibs.append(os.path.join(base, b if b.endswith(".bib") else b + ".bib"))
    for m in re.finditer(r"\\addbibresource(?:\[[^\]]*\])?\s*\{([^}]*)\}", t):
        bibs.append(os.path.join(base, m.group(1).strip()))
    sm = re.search(r"\\bibliographystyle\s*\{([^}]*)\}", t)
    style = sm.group(1).strip() if sm else ""
    return main, bibs, style


_CITE = re.compile(
    r"\\(?:[Nn]o)?(?:cite|citep|citet|citealp|citealt|citeauthor|citeyear|citeyearpar|citenum|"
    r"citeA|citeN|shortcite|Cite|Citep|Citet|Citealp|Citealt|Citeauthor|parencite|Parencite|"
    r"textcite|Textcite|autocite|Autocite|footcite|fullcite|smartcite|supercite)\*?"
    r"(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]*)\}")
_INCLUDE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}|\\(?:sub)?import\*?\s*\{([^}]*)\}\s*\{([^}]+)\}")


def tex_files_of(main_tex):
    """Follows \\input/\\include/\\subfile/\\import from the main file, like LaTeX
    (paths relative to the main file's directory). Returns the list of files."""
    base = os.path.dirname(os.path.abspath(main_tex))
    seen, order, stack = set(), [], [os.path.abspath(main_tex)]
    while stack:
        p = stack.pop()
        if p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        order.append(p)
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = _strip_comments(fh.read())
        found = []
        for m in _INCLUDE.finditer(t):
            if m.group(1):
                rel = m.group(1).strip()
            else:
                rel = os.path.join(m.group(2).strip(), m.group(3).strip())
            cand = os.path.join(base, rel)
            if not cand.endswith(".tex") and not os.path.exists(cand):
                cand += ".tex"
            found.append(os.path.abspath(cand))
        stack.extend(reversed(found))
    return order


def find_cited_keys(main_tex):
    """Collects cite keys from the main file and every file it includes.
    Returns (keys:set, nocite_all:bool, files:list)."""
    keys, star = set(), False
    files = tex_files_of(main_tex)
    for p in files:
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = _strip_comments(fh.read())
        for m in _CITE.finditer(t):
            for k in m.group(1).split(","):
                k = k.strip()
                if k == "*":
                    star = True
                elif k:
                    keys.add(k)
    return keys, star, files
