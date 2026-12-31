#!/usr/bin/env python3
"""Audit the bibliography of a LaTeX paper without changing anything.

Usage:
    python3 audit_bib.py <project-dir-or-main.tex> [--bib a.bib b.bib] [--all] [--json]

It finds the .bib files named in \\bibliography{...} (in order, like BibTeX),
collects the keys cited in all .tex files, and reports, per category, the
entries that look inconsistent or incomplete. Every item carries file:line so
the user can jump to it. Only cited entries are checked unless --all is given,
because BibTeX ignores uncited entries anyway.
"""

import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bibparse import (find_cited_keys, find_project, latex_to_unicode,  # noqa: E402
                      norm_text, parse_bib_files, parse_name, split_names)

SMALL = set("""a an the and or but nor for of on in to with by at from as via vs versus into
through between over under about per upon onto off out up than within without
toward towards across against among along""".split())

ORG_WORDS = re.compile(
    r"\b(?:association|associates|inc|llc|ltd|corp|corporation|company|team|group|department|"
    r"ministry|university|council|organi[sz]ation|foundation|institute|program|programme|"
    r"developers|committee|project|society|agency|office|bureau|center|centre|consortium|"
    r"community|network|division|press|publishing|software|labs?|board|commission|"
    r"government|service|alliance|federation|academy|administration|authority|"
    r"prevention|consortium|w3c|unesco|unicef|oecd)s?\b", re.I)

PREPRINT = re.compile(r"arxiv|biorxiv|medrxiv|psyarxiv|socarxiv|ssrn|preprints\.org|"
                      r"research\s*square|\bcorr\b|osf\.io|techrxiv|preprint", re.I)

CAP_PARTICLES = {"Van", "Von", "De", "Del", "Della", "Den", "Der", "Di", "Da", "Das", "Dos", "Du", "Le", "La", "Ten", "Ter", "Al", "El", "Bin", "Ibn"}

ACRONYMISH = re.compile(r"^[A-Z0-9][A-Z0-9\-/&.]*s?$")


def clean_title(t):
    return " ".join(latex_to_unicode(t).split())


def words_after_first(segment):
    toks = segment.split()
    return toks[1:]


def title_style(title):
    """Classifies a title as 'title', 'sentence', or 'unknown'. Ignores the first
    word of each colon/question segment, acronyms and short function words."""
    segs = re.split(r"[:?!—]|\s[–-]\s", title)
    cand = []
    for seg in segs:
        for w in words_after_first(seg):
            w2 = w.strip("\"'“”‘’()[],.;")
            if not w2 or not w2[0].isalpha():
                continue
            if w2.lower() in SMALL or ACRONYMISH.match(w2):
                continue
            cand.append(w2)
    if len(cand) < 2:
        return "unknown", []
    caps = [w for w in cand if w[0].isupper()]
    ratio = len(caps) / len(cand)
    if ratio >= 0.6:
        return "title", caps
    return "sentence", caps


def venue_lowercase_words(v):
    v = clean_title(v)
    out = []
    for w in v.split():
        w2 = w.strip("\"'()[],.;:")
        if w2 and w2[0].isalpha() and w2[0].islower() and w2.lower() not in SMALL and w2.lower() not in ("e.g.", "i.e."):
            out.append(w2)
    return out


def check_name(raw_name):
    """Returns a list of (category, message) for one author name."""
    issues = []
    if raw_name.startswith("{") and raw_name.endswith("}"):
        return issues
    if raw_name.lower() == "others":
        issues.append(("others", "author list truncated with 'others' (prints as et al.)"))
        return issues
    if ORG_WORDS.search(latex_to_unicode(raw_name)) and len(raw_name.split()) >= 2:
        return [("org", "looks like an organization but is not wrapped in double braces: '%s'" % raw_name)]
    p = parse_name(raw_name)
    given = p["first"]
    gtoks = given.split()
    if p["form"] == "single":
        issues.append(("single", "single-token name '%s' (fine for a mononym; otherwise check)" % raw_name))
    if p["form"] == "first-last" and gtoks and gtoks[-1] in CAP_PARTICLES:
        issues.append(("firstlast", "'%s' is in 'First Last' order, so BibTeX takes the last name as '%s'; write it as 'Last, First' (e.g. 'Van Horn, John D.')" % (raw_name, p["last"])))
    undotted = [t for t in gtoks if re.fullmatch(r"[A-Z]", t)]
    concat = [t for t in gtoks if re.fullmatch(r"[A-Z]{2,3}", t)]
    dotted = [t for t in gtoks if re.fullmatch(r"(?:[A-Z]\.)+", t) or re.fullmatch(r"[A-Z]\.-[A-Z]\.", t)]
    if concat:
        issues.append(("concat", "concatenated initials %s in '%s' (likely Google Scholar export; split as %s)"
                       % (concat, raw_name, " ".join(".".join(list(c)) + "." for c in concat).replace(".", ". ").replace("  ", " ").strip())))
    if undotted:
        issues.append(("undotted", raw_name))
    if dotted:
        issues.append(("dotted", raw_name))
    if gtoks and all(re.fullmatch(r"[A-Z]{1,3}|(?:[A-Z]\.)+", t) for t in gtoks):
        issues.append(("initials_only", "given name is initials only: '%s' — check whether the full name is known" % raw_name))
    if gtoks and gtoks[-1] in ("van", "von", "de", "den", "der", "dos", "da", "das", "del", "di", "du", "le", "la", "ten", "ter"):
        issues.append(("particle", "name particle at the end of the given name: '%s' (e.g. 'Houting, Jacquiline den' → 'den Houting, Jacquiline')" % raw_name))
    if re.search(r"[A-Za-z]['’‘][A-Za-z]+['’]|[a-z]['’][A-Z]", raw_name):
        issues.append(("odd", "possible missing space or stray quote in '%s'" % raw_name))
    return issues


def _given_tokens(given):
    toks = []
    for t in latex_to_unicode(given).replace(".", ". ").replace("-", " - ").split():
        t = t.strip(".")
        if not t or t == "-":
            continue
        if re.fullmatch(r"[A-Z]{2,3}", t):   # run-together initials "EB"
            toks.extend(list(t))
        else:
            toks.append(t)
    return toks


def _compatible(a, b):
    """True if two given-name token lists could be the same person written
    differently: same first name (or matching initial) and the rest compatible."""
    if not a or not b:
        return False
    if norm_text("".join(a)) == norm_text("".join(b)):
        return True  # "SoHyun" vs "So Hyun" vs "So-Hyun"
    def tok_ok(x, y):
        if len(x) == 1 or len(y) == 1:
            return x[0].lower() == y[0].lower()
        return norm_text(x) == norm_text(y)
    # first token must be a real match; two different full first names are different people
    if len(a[0]) > 1 and len(b[0]) > 1 and norm_text(a[0]) != norm_text(b[0]):
        return False
    if not tok_ok(a[0], b[0]):
        return False
    for x, y in zip(a[1:], b[1:]):
        if not tok_ok(x, y):
            return False
    return True


def name_variants(entries):
    """Groups authors by surname + first initial and returns groups where the
    same person seems to be written in different ways across entries."""
    groups = collections.defaultdict(lambda: collections.defaultdict(list))
    for e in entries:
        raw = e.get("author")
        if not raw or raw.strip().startswith("{{"):
            continue
        for nm in split_names(raw):
            if nm.lower() == "others" or (nm.startswith("{") and nm.endswith("}")):
                continue
            p = parse_name(nm)
            if not p["first"]:
                continue
            fam = norm_text(" ".join(x for x in (p["von"], p["last"]) if x))
            toks = _given_tokens(p["first"])
            if not toks:
                continue
            groups[(fam, toks[0][0].lower())][p["first"].strip()].append(e.key)
    out = []
    for (fam, ini), forms in groups.items():
        if len(forms) < 2:
            continue
        keys = list(forms)
        # cluster forms that are mutually compatible with the most complete form
        keys.sort(key=lambda f: -len(_given_tokens(f)))
        base = keys[0]
        compat = [f for f in keys if _compatible(_given_tokens(base), _given_tokens(f))]
        distinct = {re.sub(r"[.\s]", "", latex_to_unicode(f)) for f in compat}
        if len(compat) >= 2 and len(distinct) >= 2:
            out.append((fam, {f: forms[f] for f in compat}))
    return out


# What each section means for the author, used to sort and label the summary table.
SEVERITY = [  # (section prefix, short label, action, what it means)
    ("Files", "Files", "must fix", "bib file missing or unparsable"),
    ("Citations", "Cite keys", "must fix", "keys that do not resolve ([?] or a case-mismatch error)"),
    ("Duplicates", "Duplicates", "decide", "same key twice, or the same work under two keys"),
    ("Missing fields", "Missing fields", "fix", "missing title/author/year, non-numeric year, undefined @string"),
    ("Preprints", "Preprints", "decide", "may have a published version"),
    ("Author names (initials", "Initial style", "decide", "minority style of periods after initials"),
    ("Author names", "Author names", "fix", "run-together initials, unbraced organizations, 'others', particles"),
    ("Same person", "Same person, different spellings", "decide", "one person written differently across entries"),
    ("Title capitalization (review", "Mid-title capitals", "review", "usually proper nouns; fix only common nouns"),
    ("Title capitalization", "Title case", "decide", "breaks the majority convention; quotes; trailing periods"),
    ("Venue names", "Venue names", "fix", "journal/proceedings names not in official case"),
    ("DOI fields", "DOIs", "complete", "missing DOIs, DOIs stored as URLs"),
    ("Publisher / address", "Publisher/address", "complete", "causes 'empty publisher/address' BibTeX warnings"),
]
ORDER = {"must fix": 0, "fix": 1, "decide": 2, "complete": 3, "review": 4}


def classify(sec):
    for prefix, label, sev, what in SEVERITY:
        if sec.startswith(prefix):
            return label, sev, what
    return sec, "review", ""


def print_summary(R, RK):
    """A one-glance table: category, action, entries affected, example keys."""
    rows = []
    for sec, items in R.items():
        label, sev, what = classify(sec)
        keys = RK.get(sec, [])
        n = len(keys) if keys else len([i for i in items if not i.startswith(("Majority", "Middle/first"))])
        if n == 0:
            continue
        ex = ", ".join("`%s`" % k for k in keys[:4]) + (" …" if len(keys) > 4 else "")
        rows.append((ORDER.get(sev, 9), label, sev, n, what, ex))
    if not rows:
        print("## Summary\n\nNo issues found.\n")
        return
    rows.sort(key=lambda r: r[0])
    print("## Summary\n")
    print("| Category | Action | Entries | What | Examples |")
    print("|---|---|---|---|---|")
    for _, label, sev, n, what, ex in rows:
        print("| %s | %s | %d | %s | %s |" % (label, sev, n, what, ex or "—"))
    print("\nActions: must fix = output is wrong now; fix = mechanical fix; decide = authors choose; "
          "complete = fill from a checked source; review = look, usually fine.\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", help="project directory or main .tex file")
    ap.add_argument("--bib", nargs="*", help="explicit .bib files (in \\bibliography order)")
    ap.add_argument("--all", action="store_true", help="also check uncited entries")
    ap.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    args = ap.parse_args()

    main_tex, bibs, style = find_project(args.project)
    if args.bib:
        bibs = args.bib
    proj_dir = os.path.dirname(os.path.abspath(main_tex))
    missing_files = [b for b in bibs if not os.path.exists(b)]
    bibs = [b for b in bibs if os.path.exists(b)]
    entries, problems, strings = parse_bib_files(bibs)
    cited, star, tex_files = find_cited_keys(main_tex)

    rel = lambda p: os.path.relpath(p, proj_dir)
    by_key = collections.defaultdict(list)
    for e in entries:
        by_key[e.key].append(e)
    cited_lower = {k.lower() for k in cited}
    checked = [e for e in entries if args.all or star or e.key.lower() in cited_lower]

    R = collections.OrderedDict()  # section -> list of lines
    RK = collections.defaultdict(list)  # section -> keys (for the summary table)
    def add(sec, e, msg):
        R.setdefault(sec, []).append("`%s` (%s:%d) — %s" % (e.key, rel(e.path), e.line, msg) if e else msg)
        if e and e.key not in RK[sec]:
            RK[sec].append(e.key)

    # --- summary-level problems
    for b in missing_files:
        add("Files", None, "bib file named in \\bibliography but missing: %s" % rel(b))
    for p in problems:
        add("Files", None, p.replace(proj_dir + os.sep, ""))
    lower_keys = {k.lower(): k for k in by_key}
    for k in sorted(cited - set(by_key)):
        if k.lower() in lower_keys:
            add("Citations", None, "`\\cite{%s}` differs only in letter case from the bib key `%s` — BibTeX reports a case-mismatch error; make them identical" % (k, lower_keys[k.lower()]))
        else:
            add("Citations", None, "cited but not found in any bib file: `%s` (prints as [?])" % k)
        RK["Citations"].append(k)
    for k, es in by_key.items():
        if len(es) > 1:
            add("Duplicates", es[0], "key defined %d times (%s)" % (len(es), ", ".join("%s:%d" % (rel(x.path), x.line) for x in es)))

    # --- duplicates by DOI / title
    seen_doi, seen_title = {}, {}
    for e in checked:
        d = re.sub(r"^https?://(dx\.)?doi\.org/", "", e.get("doi").strip(), flags=re.I).lower()
        if d:
            if d in seen_doi:
                add("Duplicates", e, "same DOI as `%s`" % seen_doi[d])
            seen_doi.setdefault(d, e.key)
        t = norm_text(e.get("title"))
        if len(t) > 15:
            if t in seen_title:
                add("Duplicates", e, "same title as `%s`" % seen_title[t])
            seen_title.setdefault(t, e.key)

    # --- preprints
    for e in checked:
        blob = " ".join(e.get(f) for f in ("journal", "booktitle", "howpublished", "publisher", "eprint", "archiveprefix", "eprinttype", "note", "url", "doi", "institution"))
        if PREPRINT.search(blob) or e.get("doi").lower().startswith("10.48550"):
            add("Preprints (check whether a peer-reviewed version exists)", e, clean_title(e.get("title"))[:110])

    # --- titles
    styles = collections.Counter()
    per = {}
    for e in checked:
        if e.type in ("misc", "online", "electronic", "software"):
            continue
        t = clean_title(e.get("title"))
        if not t:
            add("Missing fields", e, "no title")
            continue
        s, caps = title_style(t)
        per[e.key] = (e, t, s, caps)
        if s != "unknown":
            styles[s] += 1
    major = styles.most_common(1)[0][0] if styles else "sentence"
    R.setdefault("Title capitalization", []).append(
        "Majority style: **%s case** (%d sentence / %d title). Web/software (@misc) titles are excluded — they are names." % (major, styles["sentence"], styles["title"]))
    for e, t, s, caps in per.values():
        if s != "unknown" and s != major:
            add("Title capitalization", e, "%s case, unlike the majority: %s" % (s, t))
    for e, t, s, caps in per.values():
        if s == "sentence" or (s == "unknown" and major == "sentence"):
            if re.search(r"[:?!]\s+[a-z]", t) and major == "sentence":
                add("Title capitalization", e, "lower-case word after colon/question mark (most entries capitalize it): %s" % t)
            if caps and s == "sentence":
                add("Title capitalization (review: proper nouns are fine)", e, "capitalized mid-title words %s" % ", ".join(caps))
        if t.rstrip().endswith(".") and not t.rstrip().endswith("et al."):
            add("Title capitalization", e, "title ends with a period: %s" % t)
        if t.isupper() and len(t) > 12:
            add("Title capitalization", e, "title is ALL CAPS: %s" % t)
        raw = e.get("title")
        if raw.count('"') % 2 == 1 or re.search(r"[A-Za-z]['’][a-z]{3,}", raw):
            add("Title capitalization", e, "check quotes/spacing (unbalanced quote or missing space): %s" % raw)

    # --- authors
    undotted, dotted = [], []
    for e in checked:
        for fld in ("author", "editor"):
            raw = e.get(fld)
            if not raw:
                if fld == "author" and e.type not in ("proceedings", "misc", "online", "manual"):
                    add("Missing fields", e, "no author")
                continue
            whole = raw.strip()
            if whole.startswith("{") and whole.endswith("}") and split_names(whole) == [whole]:
                continue  # braced organization
            org_and = ORG_WORDS.search(raw) and re.search(r"\band\b", raw) and not whole.startswith("{")
            if org_and:
                add("Author names", e, "organization name containing 'and' will be split into several authors: '%s' — wrap in double braces" % raw)
                continue
            for nm in split_names(raw):
                for cat, msg in check_name(nm):
                    if cat == "single" and e.type in ("misc", "online", "software", "manual"):
                        continue
                    if cat == "undotted":
                        undotted.append((e, msg))
                    elif cat == "dotted":
                        dotted.append((e, msg))
                    else:
                        add("Author names", e, msg)
    if undotted or dotted:
        R.setdefault("Author names", []).append(
            "Middle/first initials: %d names without periods, %d with periods. ACM-Reference-Format prints names as written, so pick one style (periods are the ACM DL convention)." % (len(undotted), len(dotted)))
        minority, label = (dotted, "with periods") if len(dotted) < len(undotted) else (undotted, "without periods")
        keys = collections.OrderedDict()
        for e, nm in minority:
            keys.setdefault(e.key, (e, []))[1].append(nm)
        for k, (e, nms) in keys.items():
            add("Author names (initials %s — the minority style)" % label, e, "; ".join(nms))

    # --- the same person written differently across entries
    for fam, forms in name_variants(checked):
        parts = []
        for form, keys in forms.items():
            ks = sorted(set(keys))
            parts.append("'%s' (%s%s)" % (form, ", ".join("`%s`" % k for k in ks[:4]), " …" if len(ks) > 4 else ""))
        last = None
        for e in checked:
            for nm in split_names(e.get("author")):
                p = parse_name(nm)
                if norm_text(" ".join(x for x in (p["von"], p["last"]) if x)) == fam:
                    last = " ".join(x for x in (p["von"], p["last"]) if x)
                    break
            if last:
                break
        sec = "Same person, different spellings (check; pick the fullest correct form)"
        R.setdefault(sec, []).append("%s: %s" % (last or fam, "; ".join(parts)))
        for keys in forms.values():
            for k in keys:
                if k not in RK[sec]:
                    RK[sec].append(k)

    # --- venues
    for e in checked:
        for fld in ("journal", "booktitle"):
            if fld == "booktitle" and e.type in ("incollection", "inbook"):
                continue  # a book title, which follows the title convention
            v = e.get(fld)
            if v and not PREPRINT.search(v):
                low = venue_lowercase_words(v)
                if low:
                    add("Venue names", e, "%s has lower-case words %s: %s" % (fld, low, clean_title(v)))

    # --- fields
    for e in checked:
        y = e.get("year").strip()
        if not y and e.type not in ():
            add("Missing fields", e, "no year")
        elif y and not re.fullmatch(r"\d{4}[a-z]?", y):
            add("Missing fields", e, "non-numeric year '%s' (ACM style prints e.g. 'n.d..')" % y)
        d = e.get("doi").strip()
        if d and re.match(r"https?://", d):
            add("DOI fields", e, "DOI stored as a URL (%s); ACM-Reference-Format strips it, other styles may not" % d)
        if not d and e.type in ("article", "inproceedings", "incollection", "inbook", "conference"):
            add("DOI fields", e, "no DOI (%s) — try crossref_check.py --find-dois" % e.type)
        for m in e.macros_used:
            if m not in strings and not re.fullmatch(r"jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec", m):
                add("Missing fields", e, "uses @string macro '%s' that is not defined before this entry (check \\bibliography order)" % m)

    # --- publisher / address (what ACM-Reference-Format warns about)
    acm_pubs = collections.Counter()
    for e in checked:
        doi = e.get("doi").lower()
        pub, addr = e.get("publisher"), e.get("address")
        org = e.get("organization")
        if e.type in ("inproceedings", "conference", "book", "incollection", "inbook", "proceedings"):
            miss = [f for f, v in (("publisher", pub), ("address", addr)) if not v]
            if miss:
                hint = " (has organization='%s'; ACM style wants publisher)" % org if org and "publisher" in miss else ""
                add("Publisher / address (BibTeX warnings)", e, "missing %s%s" % (" and ".join(miss), hint))
        if e.type in ("inproceedings", "conference") and doi.startswith("10.1145/"):
            acm_pubs["%s | %s" % (pub or "(none)", addr or "(none)")] += 1
    if len(acm_pubs) > 1:
        add("Publisher / address (BibTeX warnings)", None,
            "ACM proceedings (DOI 10.1145) use %d different publisher/address combinations: %s"
            % (len(acm_pubs), "; ".join("%s ×%d" % kv for kv in acm_pubs.most_common())))
    loc = [e for e in checked if e.type == "inproceedings" and (e.get("location") or e.get("series"))]
    if loc and len(loc) < len([e for e in checked if e.type == "inproceedings"]):
        for e in loc:
            add("Publisher / address (BibTeX warnings)", e, "has location/series (%s / %s) unlike most proceedings entries" % (e.get("location") or "-", e.get("series") or "-"))

    # ------------------------------------------------------------ output
    header = {
        "main": rel(main_tex), "bib_files": [rel(b) for b in bibs], "style": style,
        "entries": len(entries), "checked": len(checked), "cited_keys": len(cited),
        "nocite_all": star,
    }
    if args.json:
        print(json.dumps({"summary": header, "sections": R, "keys": RK}, indent=1, ensure_ascii=False))
        return
    print("# Bibliography audit\n")
    print("- Main file: `%s`; style: `%s`" % (header["main"], style or "?"))
    print("- Bib files (BibTeX reads them in this order): %s" % ", ".join("`%s`" % b for b in header["bib_files"]))
    print("- Entries: %d; checked: %d%s; .tex files scanned: %d" % (len(entries), len(checked), " (\\nocite{*})" if star else " (cited only)", len(tex_files)))
    if style and style != "ACM-Reference-Format":
        print("- NOTE: style is `%s`, not ACM-Reference-Format. Check whether it changes title case (then protect proper nouns with braces) and how it prints names." % style)
    print()
    print_summary(R, RK)
    for sec, items in R.items():
        print("## %s (%d)\n" % (sec, len(items)))
        for it in items:
            print("- " + it)
        print()


if __name__ == "__main__":
    main()
