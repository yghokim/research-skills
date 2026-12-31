#!/usr/bin/env python3
"""Mechanical, reviewable fixes to author/editor names. Dry run by default.

Usage:
    python3 fix_names.py <file.bib | project-dir | main.tex> [--keys k1 k2 ...] [--dot-initials] [--brace KEY ...] [--write]

  --dot-initials  Add periods to bare initials and split concatenated ones in
                  'Last, First' names: "Gray, Carol A" -> "Gray, Carol A.",
                  "Edwards, Kelly AM" -> "Edwards, Kelly A. M.". Names in
                  'First Last' order and braced organizations are left alone
                  (reported, so they can be fixed by hand).
  --brace KEY     Wrap the whole author field of KEY in an extra pair of braces,
                  for organization authors ("{{Korean Ministry of Health and Welfare}}").
  --write         Apply the changes. Without it, a unified diff is printed.

Only the value of the touched field changes; spacing, field order, comments and
everything else in the file stay byte-identical.
"""

import argparse
import difflib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bibparse import find_project, parse_bib  # noqa: E402


def dot_given(name):
    if name.startswith("{") and name.endswith("}"):
        return name, None
    depth, commas = 0, []
    for i, c in enumerate(name):
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == "," and depth == 0:
            commas.append(i)
    if not commas:
        toks = name.split()
        if any(re.fullmatch(r"[A-Z]{1,3}", t) for t in toks[:-1]):
            return name, "skipped (First Last order): '%s'" % name
        return name, None
    head, given = name[:commas[-1] + 1], name[commas[-1] + 1:]
    lead = given[:len(given) - len(given.lstrip())]
    toks = given.split()
    new = []
    for t in toks:
        if re.fullmatch(r"[A-Z]{1,3}", t):
            new.append(" ".join(c + "." for c in t))
        elif re.fullmatch(r"([A-Z]\.){2,3}", t):
            new.append(" ".join(c + "." for c in t.replace(".", "")))
        else:
            new.append(t)
    return head + (lead or " ") + " ".join(new), None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bib", help="a .bib file, or the project directory / main .tex (then every bib file it uses)")
    ap.add_argument("--keys", nargs="*")
    ap.add_argument("--dot-initials", action="store_true")
    ap.add_argument("--brace", nargs="*", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    if args.bib.endswith(".bib"):
        targets = [args.bib]
    else:
        _, targets, _ = find_project(args.bib)
        targets = [t for t in targets if os.path.exists(t)]
    for t in targets:
        process(t, args)


def process(bibfile, args):
    with open(bibfile, encoding="utf-8") as fh:
        text = fh.read()
    entries, problems = parse_bib(bibfile, {})
    for p in problems:
        print("warning: " + p, file=sys.stderr)
    edits, notes = [], []
    for e in entries:
        if args.keys and e.key not in args.keys and e.key not in args.brace:
            continue
        for fld in ("author", "editor"):
            f = e.fields.get(fld)
            if not f or f["kind"] not in ("brace", "quote"):
                continue
            inner_start, inner_end = f["start"] + 1, f["end"] - 1
            raw = text[inner_start:inner_end]
            new = raw
            if fld == "author" and e.key in args.brace and not (raw.strip().startswith("{") and raw.strip().endswith("}")):
                new = "{" + raw.strip() + "}"
            elif args.dot_initials:
                parts = re.split(r"(\s+and\s+)", raw)
                out = []
                for part in parts:
                    if re.fullmatch(r"\s+and\s+", part):
                        out.append(part)
                        continue
                    lead = part[:len(part) - len(part.lstrip())]
                    trail = part[len(part.rstrip()):]
                    fixed, note = dot_given(part.strip())
                    if note:
                        notes.append("%s: %s" % (e.key, note))
                    out.append(lead + fixed + trail)
                new = "".join(out)
            if new != raw:
                edits.append((inner_start, inner_end, new))
    if not edits:
        print("%s: no changes." % bibfile)
    new_text = text
    for s, t, rep in sorted(edits, reverse=True):
        new_text = new_text[:s] + rep + new_text[t:]
    if edits:
        if args.write:
            with open(bibfile, "w", encoding="utf-8") as fh:
                fh.write(new_text)
            print("Updated %d field(s) in %s" % (len(edits), bibfile))
        else:
            sys.stdout.writelines(difflib.unified_diff(text.splitlines(True), new_text.splitlines(True),
                                                       bibfile, bibfile + " (fixed)"))
    for n in notes:
        print("note: " + n)


if __name__ == "__main__":
    main()
