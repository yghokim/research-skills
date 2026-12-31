#!/usr/bin/env python3
"""Cross-check bibliography entries against DOI metadata, find missing DOIs,
and look for published versions of preprints. Never edits files.

Usage:
    python3 crossref_check.py <project-dir-or-main.tex> [--keys k1 k2 ...]
        [--verify] [--find-dois] [--preprints] [--all] [--cache DIR]

Modes (default: --verify):
  --verify     For entries with a DOI, fetch the registered metadata (Crossref,
               falling back to doi.org content negotiation for DataCite DOIs such
               as arXiv) and report mismatches in title, authors, year, volume,
               issue, pages, and venue.
  --find-dois  For journal/conference entries without a DOI, search Crossref by
               title + first author and report likely DOIs with a similarity score.
  --preprints  For arXiv/other preprints, look for a peer-reviewed version via
               Semantic Scholar and a Crossref title search.

Set CROSSREF_MAILTO=you@example.org to join Crossref's "polite" pool (faster,
more reliable). Nothing is sent unless you set it.
"""

import argparse
import collections
import difflib
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bibparse import (find_cited_keys, find_project, latex_to_unicode,  # noqa: E402
                      norm_text, parse_bib_files, parse_name, split_names)

UA = "polish-hci-manuscript/1.0 (bibliography checker)"
if os.environ.get("CROSSREF_MAILTO"):
    UA += " mailto:" + os.environ["CROSSREF_MAILTO"]


def http_json(url, accept="application/json", cache=None, delay=0.2):
    if cache:
        fn = os.path.join(cache, hashlib.sha1((accept + " " + url).encode("utf-8")).hexdigest() + ".json")
        if os.path.exists(fn):
            with open(fn, encoding="utf-8") as fh:
                return json.load(fh)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as ex:
            if ex.code in (404, 400):
                return None
            if ex.code == 429 or ex.code >= 500:
                time.sleep(2 * (attempt + 1))
                continue
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(1 + attempt)
    else:
        return None
    if cache:
        with open(fn, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    time.sleep(delay)
    return data


def bare_doi(d):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (d or "").strip(), flags=re.I).strip()


def fetch_doi(doi, cache):
    """Returns a normalized dict or None. Source: Crossref, else doi.org CSL-JSON."""
    q = urllib.parse.quote(doi, safe="/()")
    d = http_json("https://api.crossref.org/works/" + q, cache=cache)
    if d and "message" in d:
        m = d["message"]
        def year_of(k):
            try:
                return m[k]["date-parts"][0][0]
            except (KeyError, IndexError, TypeError):
                return None
        title = (m.get("title") or [""])[0]
        sub = (m.get("subtitle") or [""])
        return {
            "source": "Crossref",
            "title": html.unescape(title), "subtitle": html.unescape(sub[0]) if sub and sub[0] else "",
            "authors": [{"family": a.get("family", a.get("name", "")), "given": a.get("given", "")} for a in m.get("author", [])],
            "container": html.unescape((m.get("container-title") or [""])[0]),
            "years": {"issued": year_of("issued"), "print": year_of("published-print"), "online": year_of("published-online")},
            "volume": m.get("volume", ""), "issue": m.get("issue", ""),
            "page": m.get("page", "") or m.get("article-number", ""),
            "publisher": m.get("publisher", ""), "type": m.get("type", ""),
            "event": (m.get("event") or {}).get("location", ""),
        }
    c = http_json("https://doi.org/" + q, accept="application/vnd.citationstyles.csl+json", cache=cache)
    if not c:
        return None
    issued = (c.get("issued") or {}).get("date-parts", [[None]])[0][0]
    return {
        "source": "doi.org (CSL-JSON)",
        "title": c.get("title", ""), "subtitle": "",
        "authors": [{"family": a.get("family", a.get("literal", "")), "given": a.get("given", "")} for a in c.get("author", [])],
        "container": c.get("container-title", "") if isinstance(c.get("container-title"), str) else "",
        "years": {"issued": issued, "print": None, "online": None},
        "volume": str(c.get("volume", "")), "issue": str(c.get("issue", "")), "page": str(c.get("page", "")),
        "publisher": c.get("publisher", ""), "type": c.get("type", ""), "event": "",
    }


def bib_family(name):
    if name.strip().startswith("{") and name.strip().endswith("}"):
        return name.strip()[1:-1]
    p = parse_name(name)
    return " ".join(x for x in (p["von"], p["last"]) if x)


def verify(entries, cache, rel):
    out, ok, missing = [], 0, []
    kinds = collections.OrderedDict((k, []) for k in ("authors", "given names", "year", "title", "venue", "volume", "number", "pages"))
    for e in entries:
        doi = bare_doi(e.get("doi"))
        if not doi:
            continue
        m = fetch_doi(doi, cache)
        if not m:
            missing.append("`%s` (%s) — DOI %s did not resolve to metadata (check it on https://doi.org/%s)" % (e.key, rel(e), doi, doi))
            continue
        issues = []
        bt = e.get("title")
        if norm_text(bt) not in (norm_text(m["title"]), norm_text(m["title"] + m["subtitle"])):
            ratio = difflib.SequenceMatcher(None, norm_text(bt), norm_text(m["title"] + m["subtitle"])).ratio()
            issues.append("title differs (similarity %.2f)\n    bib: %s\n    doi: %s" % (ratio, latex_to_unicode(bt), m["title"] + (": " + m["subtitle"] if m["subtitle"] else "")))
        names = split_names(e.get("author"))
        if names and m["authors"]:
            bf = [norm_text(bib_family(n)) for n in names if n.lower() != "others"]
            mf = [norm_text(a["family"]) for a in m["authors"]]
            trunc = any(n.lower() == "others" for n in names)
            if (bf != mf and not (trunc and mf[:len(bf)] == bf)) or (trunc and len(mf) > len(bf)):
                issues.append("authors differ (bib %d%s, doi %d)\n    bib: %s\n    doi: %s" % (
                    len(bf), " + others" if trunc else "", len(mf), latex_to_unicode(e.get("author")),
                    " and ".join(("%s, %s" % (a["family"], a["given"])).strip(", ") for a in m["authors"])))
            else:
                gd = []
                for n, a in zip([n for n in names if n.lower() != "others"], m["authors"]):
                    p = parse_name(n)
                    g1, g2 = norm_text(p["first"]), norm_text(a["given"])
                    if g1 and g2 and not (g1.startswith(g2) or g2.startswith(g1)):
                        gd.append("%s vs %s" % (latex_to_unicode(n), (a["given"] + " " + a["family"]).strip()))
                if gd:
                    issues.append("given names differ: " + "; ".join(gd))
        by = (e.get("year") or "").strip()
        ys = [y for y in m["years"].values() if y]
        if by and ys and by[:4] not in [str(y) for y in ys]:
            issues.append("year bib %s vs doi %s" % (by, ", ".join("%s %s" % (k, v) for k, v in m["years"].items() if v)))
        for bf_, mf_ in (("volume", "volume"), ("number", "issue")):
            bv, mv = e.get(bf_).strip(), str(m[mf_] or "").strip()
            if bv and mv and norm_text(bv) != norm_text(mv):
                issues.append("%s bib %s vs doi %s" % (bf_, bv, mv))
            elif mv and not bv and e.type == "article":
                issues.append("%s missing in bib (doi: %s)" % (bf_, mv))
        bp, mp = e.get("pages").strip(), str(m["page"] or "").strip()
        if bp and mp and norm_text(bp) != norm_text(mp):
            issues.append("pages bib %s vs doi %s" % (bp, mp))
        elif mp and not bp and e.type in ("article", "inproceedings"):
            issues.append("pages missing in bib (doi: %s)" % mp)
        bv = e.get("journal") or e.get("booktitle")
        if bv and m["container"] and norm_text(bv) != norm_text(m["container"]):
            issues.append("venue bib '%s' vs doi '%s'" % (latex_to_unicode(bv), m["container"]))
        for i in issues:
            k = i.split(" ")[0] if not i.startswith("given names") else "given names"
            if k in kinds and e.key not in kinds[k]:
                kinds[k].append(e.key)
        if issues:
            out.append("### `%s` (%s) — DOI %s [%s]\n" % (e.key, rel(e), doi, m["source"]) + "\n".join("- " + i for i in issues))
        else:
            ok += 1
    return out, ok, missing, kinds


def crossref_search(title, author, cache, rows=5, types=None):
    q = {"query.bibliographic": title, "rows": str(rows),
         "select": "DOI,title,subtitle,author,container-title,issued,published-print,published-online,type,page,volume,issue,article-number"}
    if author:
        q["query.author"] = author
    if types:
        q["filter"] = ",".join("type:" + t for t in types)
    d = http_json("https://api.crossref.org/works?" + urllib.parse.urlencode(q), cache=cache)
    if d is None:
        return None  # network failure or rate limit, as opposed to "no results"
    return d.get("message", {}).get("items", [])


PREPRINT_DOI = re.compile(r"^10\.(48550|2139|1101|31234|31219|21203|20944|36227|22541|31235)/", re.I)
BIB_TO_CR_TYPE = {"article": {"journal-article"}, "inproceedings": {"proceedings-article"},
                  "conference": {"proceedings-article"}, "incollection": {"book-chapter", "book-part", "book-section"}}


def is_preprint_record(it):
    return it.get("type") == "posted-content" or bool(PREPRINT_DOI.match(it.get("DOI", "")))


def describe(it):
    t = (it.get("title") or [""])[0]
    au = it.get("author") or []
    first = au[0].get("family", "") if au else ""
    y = (it.get("issued") or {}).get("date-parts", [[None]])[0][0]
    tag = " [PREPRINT record, not a published version]" if is_preprint_record(it) else ""
    return "%s%s (%s%s, %s) %s — %s" % (it.get("DOI"), tag, first, " et al." if len(au) > 1 else "", y,
                                       (it.get("container-title") or [""])[0], html.unescape(t))


def compare_candidate(e, it):
    """Scores a Crossref search hit against a bib entry. Returns (score, checks, diffs)."""
    title = latex_to_unicode(e.get("title"))
    ct = (it.get("title") or [""])[0]
    sub = (it.get("subtitle") or [""])
    full = ct + (" " + sub[0] if sub and sub[0] else "")
    tr = max(difflib.SequenceMatcher(None, norm_text(title), norm_text(ct)).ratio(),
             difflib.SequenceMatcher(None, norm_text(title), norm_text(full)).ratio())
    checks, diffs = ["title %.2f" % tr], []
    names = [n for n in split_names(e.get("author")) if n.lower() != "others"]
    au = it.get("author") or []
    author_ok = None
    if names and au:
        author_ok = norm_text(bib_family(names[0])) == norm_text(au[0].get("family", au[0].get("name", "")))
        if author_ok:
            checks.append("first author ✓")
        else:
            diffs.append("first author bib '%s' vs '%s'" % (latex_to_unicode(bib_family(names[0])), au[0].get("family", au[0].get("name", ""))))
        if len(au) != len(names) and not any(n.lower() == "others" for n in split_names(e.get("author"))):
            diffs.append("author count bib %d vs %d" % (len(names), len(au)))
    elif names and not au:
        checks.append("no authors in registry")
    by = re.match(r"\d{4}", e.get("year") or "")
    years = []
    for k in ("issued", "published-print", "published-online"):
        try:
            y = (it.get(k) or {}).get("date-parts", [[None]])[0][0]
        except (IndexError, TypeError):
            y = None
        if y:
            years.append(int(y))
    year_ok = None
    if by and years:
        year_ok = any(abs(int(by.group(0)) - y) <= 1 for y in years)
        (checks if year_ok else diffs).append("year ✓" if year_ok else "year bib %s vs %s" % (by.group(0), "/".join(map(str, sorted(set(years))))))
    bv = latex_to_unicode(e.get("journal") or e.get("booktitle"))
    cv = (it.get("container-title") or [""])[0]
    venue_ok = None
    if bv and cv:
        nb, nc = norm_text(bv), norm_text(cv)
        venue_ok = nb == nc or nb in nc or nc in nb or difflib.SequenceMatcher(None, nb, nc).ratio() >= 0.8
        (checks if venue_ok else diffs).append("venue ✓" if venue_ok else "venue bib '%s' vs '%s'" % (bv, html.unescape(cv)))
    bp, cp = e.get("pages"), it.get("page") or it.get("article-number") or ""
    if bp and cp:
        first_b = re.split(r"[-–]+", bp)[0].strip()
        first_c = re.split(r"[-–]+", str(cp))[0].strip()
        (checks if first_b == first_c else diffs).append("pages ✓" if first_b == first_c else "pages bib %s vs %s" % (bp, cp))
    bvol, cvol = e.get("volume"), it.get("volume")
    if bvol and cvol and norm_text(bvol) != norm_text(cvol):
        diffs.append("volume bib %s vs %s" % (bvol, cvol))
    want = BIB_TO_CR_TYPE.get(e.type)
    if want and it.get("type") and it.get("type") not in want:
        diffs.append("record type %s (bib is @%s) — possibly a reprint, chapter, or different version" % (it.get("type"), e.type))
    if is_preprint_record(it):
        diffs.append("this is a preprint record")
    score = tr + 0.15 * bool(author_ok) + 0.1 * bool(year_ok) + 0.1 * bool(venue_ok) - 0.3 * is_preprint_record(it)
    return score, checks, diffs


def find_dois(entries, cache, rel):
    out, counts = [], collections.Counter()
    for e in entries:
        if bare_doi(e.get("doi")) or e.type not in ("article", "inproceedings", "incollection", "conference"):
            continue
        if re.search(r"arxiv|preprint|ssrn|rxiv", " ".join(e.get(f) for f in ("journal", "eprint", "archiveprefix", "howpublished")), re.I):
            continue  # handled by --preprints
        title = latex_to_unicode(e.get("title"))
        names = split_names(e.get("author"))
        fam = bib_family(names[0]) if names else ""
        items = crossref_search(title, latex_to_unicode(fam), cache)
        if items is None:
            counts["failed"] += 1
            out.append("- FAILED `%s` (%s) — Crossref did not answer (timeout or rate limit); rerun later, results are cached" % (e.key, rel(e)))
            continue
        scored = sorted((compare_candidate(e, it) + (it,) for it in items), key=lambda x: -x[0])
        if not scored or scored[0][0] < 0.75:
            counts["none"] += 1
            out.append("- NONE `%s` (%s) — no confident match (books, web pages, and some venues have no DOI)" % (e.key, rel(e)))
            continue
        score, checks, diffs, it = scored[0]
        tr = float(checks[0].split()[1])
        if tr >= 0.95 and not diffs:
            counts["strong"] += 1
            out.append("- STRONG `%s` (%s) — %s [%s]" % (e.key, rel(e), it.get("DOI"), ", ".join(checks)))
        else:
            counts["check"] += 1
            out.append("- CHECK `%s` (%s) — %s [%s]; differs: %s\n    candidate: %s" % (
                e.key, rel(e), it.get("DOI"), ", ".join(checks), "; ".join(diffs) or "title similarity below 0.95", describe(it)))
            alts = [x for x in scored[1:3] if x[0] >= 0.75]
            for a in alts:
                out.append("    alternative: %s [%s%s]" % (describe(a[3]), ", ".join(a[1]), "; differs: " + "; ".join(a[2]) if a[2] else ""))
    head = ("STRONG = title ≥ 0.95 and first author, year (±1), venue, pages, record type all consistent: safe to add "
            "(the --verify run after adding re-checks every field). CHECK = look at the listed differences before adding. "
            "Counts: %d strong, %d check, %d none, %d lookup failed." % (counts["strong"], counts["check"], counts["none"], counts["failed"]))
    return [head, ""] + out


ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5})(v\d+)?|([a-z\-]+(\.[A-Z]{2})?/\d{7})")


def preprints(entries, cache, rel):
    out = []
    for e in entries:
        blob = " ".join(e.get(f) for f in ("journal", "booktitle", "howpublished", "eprint", "archiveprefix", "note", "url", "doi", "publisher"))
        if not re.search(r"arxiv|biorxiv|medrxiv|psyarxiv|ssrn|\bcorr\b|preprint|10\.48550|10\.1101|10\.31234", blob, re.I):
            continue
        title = latex_to_unicode(e.get("title"))
        lines = []
        m = ARXIV_ID.search(e.get("eprint") or blob)
        if m and re.search(r"arxiv|10\.48550", blob, re.I):
            aid = m.group(1) or m.group(3)
            s2 = http_json("https://api.semanticscholar.org/graph/v1/paper/arXiv:%s?fields=title,venue,year,externalIds,publicationVenue,journal,publicationTypes" % aid, cache=cache, delay=1.0)
            if s2:
                ext = s2.get("externalIds") or {}
                doi = ext.get("DOI", "")
                venue = s2.get("venue") or ((s2.get("journal") or {}).get("name") or "")
                if doi and not doi.lower().startswith("10.48550"):
                    lines.append("Semantic Scholar links a non-arXiv DOI: %s (venue: %s, %s)" % (doi, venue or "?", s2.get("year")))
                elif venue and not re.search(r"arxiv", venue, re.I):
                    lines.append("Semantic Scholar lists venue '%s' (%s) but no DOI — verify" % (venue, s2.get("year")))
            else:
                lines.append("Semantic Scholar lookup failed or was rate-limited (retry later)")
        items = crossref_search(title, "", cache, rows=5, types=["journal-article", "proceedings-article", "book-chapter"])
        if items is None:
            lines.append("Crossref search failed (timeout or rate limit); rerun later")
            items = []
        for it in items:
            r = difflib.SequenceMatcher(None, norm_text(title), norm_text((it.get("title") or [""])[0])).ratio()
            if r >= 0.85 and not is_preprint_record(it):
                lines.append("Crossref has a peer-reviewed record (title match %.2f): %s" % (r, describe(it)))
        if lines:
            out.append("### `%s` (%s)\n%s\n" % (e.key, rel(e), title) + "\n".join("- " + l for l in lines))
        else:
            out.append("### `%s` (%s)\n%s\n- no published version found (cite the preprint; ACM style: @misc with eprint/archivePrefix/primaryClass)" % (e.key, rel(e), title))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--bib", nargs="*")
    ap.add_argument("--keys", nargs="*", help="only these keys")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--find-dois", action="store_true")
    ap.add_argument("--preprints", action="store_true")
    ap.add_argument("--all", action="store_true", help="include uncited entries")
    ap.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "polish-hci-manuscript-cache"))
    args = ap.parse_args()
    if not (args.verify or args.find_dois or args.preprints):
        args.verify = True
    os.makedirs(args.cache, exist_ok=True)

    main_tex, bibs, _ = find_project(args.project)
    if args.bib:
        bibs = args.bib
    proj = os.path.dirname(os.path.abspath(main_tex))
    entries, problems, _ = parse_bib_files([b for b in bibs if os.path.exists(b)])
    cited, star, _ = find_cited_keys(main_tex)
    cl = {k.lower() for k in cited}
    sel = [e for e in entries if (args.all or star or e.key.lower() in cl)]
    if args.keys:
        ks = set(args.keys)
        sel = [e for e in sel if e.key in ks]
    rel = lambda e: "%s:%d" % (os.path.relpath(e.path, proj), e.line)

    if args.verify:
        n = sum(1 for e in sel if bare_doi(e.get("doi")))
        print("# DOI cross-check (%d entries with a DOI)\n" % n)
        out, ok, missing, kinds = verify(sel, args.cache, rel)
        print("%d match the registered metadata; %d differ; %d did not resolve.\n" % (ok, len(out), len(missing)))
        rows = [(k, v) for k, v in kinds.items() if v]
        if rows:
            print("| Difference | Entries | Examples |")
            print("|---|---|---|")
            for k, v in rows:
                print("| %s | %d | %s |" % (k, len(v), ", ".join("`%s`" % x for x in v[:4]) + (" …" if len(v) > 4 else "")))
            print()
        print("Registered metadata can itself be wrong (missing co-authors, re-registration years, garbled names). Confirm each difference on the publisher page before editing.\n")
        for o in out:
            print(o + "\n")
        for mline in missing:
            print("- " + mline)
        print()
    if args.find_dois:
        print("# Missing DOIs\n")
        for o in find_dois(sel, args.cache, rel):
            print(o)
        print()
    if args.preprints:
        print("# Preprints\n")
        for o in preprints(sel, args.cache, rel):
            print(o + "\n")


if __name__ == "__main__":
    main()
