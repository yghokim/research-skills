#!/usr/bin/env python3
"""Build the paper outside the source tree and summarize bibliography problems.

Usage:
    python3 build_check.py <project-dir-or-main.tex> [--engine auto|latexmk|pdflatex|tectonic]
        [--png] [--bib-only] [--out DIR]

- Writes nothing into the project. By default every run gets a fresh temp
  directory; pass --out only for a directory that no one else uses.
- Engine order for auto: latexmk, then pdflatex+bibtex, then tectonic.
- Reports BibTeX warnings grouped by kind, undefined citations/references, and
  LaTeX errors. With --png, renders the reference-list pages to PNG (needs
  pdftoppm/pdftotext from poppler).
- If the full build fails (for example, a project-local acmart.cls that is newer
  than the local TeX installation), it falls back automatically to a
  bibliography-only check: BibTeX runs on just the cited keys with the
  project's .bst, which is what the warnings are about. --bib-only skips the
  full build and does only that.

Tectonic caveats: it is XeTeX-based, so line/page breaks differ slightly from
Overleaf's pdfLaTeX; its built-in BibTeX drops spaces inside @string macro values
(e.g. "Mar1,2026"); and its TeX bundle can be older than a project's acmart.cls
(errors such as an unknown 'artifact' key). Treat those as environment issues.
"""

import argparse
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bibparse import find_cited_keys, find_project  # noqa: E402


def run(cmd, cwd, env=None, timeout=900):
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace", timeout=timeout)
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired:
        return 124, "timeout after %ds: %s" % (timeout, " ".join(cmd))


def pick_engine(engine):
    if engine != "auto":
        return engine
    e = next((x for x in ("latexmk", "pdflatex", "tectonic") if shutil.which(x)), None)
    if not e:
        sys.exit("No TeX engine found (latexmk, pdflatex or tectonic). On macOS: `brew install tectonic`.")
    return e


def tex_env(proj):
    env = dict(os.environ)
    for var in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS"):
        env[var] = proj + os.pathsep + env.get(var, "")
    return env


def full_build(main_tex, out, engine):
    proj = os.path.dirname(os.path.abspath(main_tex))
    name = os.path.splitext(os.path.basename(main_tex))[0]
    env = tex_env(proj)
    log = []
    if engine == "latexmk":
        rc, o = run(["latexmk", "-pdf", "-interaction=nonstopmode", "-outdir=" + out, os.path.basename(main_tex)], proj, env)
        log.append(o)
    elif engine == "pdflatex":
        rc = 0
        for st in (["pdflatex", "-interaction=nonstopmode", "-output-directory", out, os.path.basename(main_tex)],
                   ["bibtex", name],
                   ["pdflatex", "-interaction=nonstopmode", "-output-directory", out, os.path.basename(main_tex)],
                   ["pdflatex", "-interaction=nonstopmode", "-output-directory", out, os.path.basename(main_tex)]):
            r, o = run(st, out if st[0] == "bibtex" else proj, env)
            log.append(o)
            rc = rc or r
    else:
        rc, o = run(["tectonic", "-X", "compile", os.path.basename(main_tex), "--outdir", out,
                     "--keep-logs", "--keep-intermediates"], proj, env)
        log.append(o)
    return rc, "\n".join(log), os.path.join(out, name)


def bib_only(main_tex, bibs, style, out, engine):
    """BibTeX on just the cited keys, with the project's .bst and .bib files."""
    proj = os.path.dirname(os.path.abspath(main_tex))
    d = os.path.join(out, "bibonly")
    os.makedirs(d, exist_ok=True)
    keys, star, _ = find_cited_keys(main_tex)
    names = []
    for i, b in enumerate(bibs):
        nm = "bib%d" % (i + 1)
        shutil.copy(b, os.path.join(d, nm + ".bib"))
        names.append(nm)
    style = style or "ACM-Reference-Format"
    bst = os.path.join(proj, style + ".bst")
    if os.path.exists(bst):
        shutil.copy(bst, d)
    cites = "*" if star else ",".join(sorted(keys))
    if shutil.which("bibtex"):
        with open(os.path.join(d, "refs.aux"), "w") as fh:
            fh.write("\\relax\n")
            for k in (["*"] if star else sorted(keys)):
                fh.write("\\citation{%s}\n" % k)
            fh.write("\\bibstyle{%s}\n\\bibdata{%s}\n" % (style, ",".join(names)))
        rc, o = run(["bibtex", "refs"], d)
        return rc, o, os.path.join(d, "refs"), "bibtex"
    # no standalone bibtex: compile a minimal document with the installed acmart
    with open(os.path.join(d, "refs.tex"), "w") as fh:
        fh.write("\\documentclass[sigconf]{acmart}\n\\settopmatter{printacmref=false}\n\\setcopyright{none}\n"
                 "\\begin{document}\n\\title{Bibliography check}\n\\maketitle\n\\nocite{%s}\n"
                 "\\bibliographystyle{%s}\n\\bibliography{%s}\n\\end{document}\n" % (cites, style, ",".join(names)))
    if engine == "tectonic" or not shutil.which("pdflatex"):
        rc, o = run(["tectonic", "-X", "compile", "refs.tex", "--keep-logs", "--keep-intermediates"], d)
    else:
        rc, o = run(["latexmk", "-pdf", "-interaction=nonstopmode", "refs.tex"], d) if shutil.which("latexmk") else run(["pdflatex", "refs.tex"], d)
    return rc, o, os.path.join(d, "refs"), engine


def report_blg(stem, title="BibTeX warnings"):
    blg = stem + ".blg"
    if not os.path.exists(blg):
        print("## BibTeX\n\n- No .blg file found (BibTeX did not run).\n")
        return
    with open(blg, encoding="utf-8", errors="replace") as fh:
        txt = fh.read()
    groups = collections.OrderedDict()
    for m in re.finditer(r"Warning--(.+?) in ([^\s]+)\s*$", txt, re.M):
        groups.setdefault(m.group(1).strip(), []).append(m.group(2))
    other = [l for l in re.findall(r"^Warning--(.+)$", txt, re.M) if not re.search(r" in [^\s]+\s*$", l)]
    errs = re.findall(r"^(.*error message.*|I couldn't open .*|Repeated entry.*|I was expecting .*|Case mismatch.*)$", txt, re.M | re.I)
    total = sum(len(v) for v in groups.values()) + len(other)
    print("## %s (%d)\n" % (title, total))
    for k, v in groups.items():
        print("- %s (%d): %s" % (k, len(v), ", ".join("`%s`" % x for x in v)))
    for l in other:
        print("- " + l)
    for l in errs:
        print("- ERROR: " + l)
    print()


def report_log(stem):
    logf = stem + ".log"
    if not os.path.exists(logf):
        return
    with open(logf, encoding="utf-8", errors="replace") as fh:
        lt = fh.read()
    cites = sorted(set(re.findall(r"Citation [`']([^']+)' (?:on page \d+ )?undefined", lt)))
    refs = sorted(set(re.findall(r"Reference [`']([^']+)' on page \d+ undefined", lt)))
    multi = sorted(set(re.findall(r"Label [`']([^']+)' multiply defined", lt)))
    errors = re.findall(r"^! (.+)$", lt, re.M)
    print("## LaTeX log\n")
    print("- Undefined citations: %s" % (", ".join("`%s`" % c for c in cites) or "none"))
    print("- Undefined references: %s" % (", ".join("`%s`" % c for c in refs) or "none"))
    print("- Multiply defined labels: %s" % (", ".join("`%s`" % c for c in multi) or "none"))
    print("- Errors: %s" % ("; ".join(sorted(set(errors))[:10]) or "none"))
    print()


def first_error(console, stem):
    txt = console
    if os.path.exists(stem + ".log"):
        with open(stem + ".log", encoding="utf-8", errors="replace") as fh:
            txt += "\n" + fh.read()
    m = re.search(r"^(?:!|error:)\s*(.+)$", txt, re.M)
    return m.group(1).strip() if m else "\n".join(console.strip().splitlines()[-5:])


def render_refs(stem, out):
    pdf = stem + ".pdf"
    if not (os.path.exists(pdf) and shutil.which("pdftotext") and shutil.which("pdftoppm")):
        print("(--png skipped: needs the PDF plus pdftotext and pdftoppm)\n")
        return
    _, o = run(["pdfinfo", pdf], out) if shutil.which("pdfinfo") else (0, "")
    m = re.search(r"Pages:\s+(\d+)", o)
    n = int(m.group(1)) if m else 60
    start = end = None
    for p in range(1, n + 1):
        _, t = run(["pdftotext", "-f", str(p), "-l", str(p), pdf, "-"], out)
        if start is None and re.search(r"^\s*(REFERENCES|References|Bibliography)\s*$", t, re.M):
            start = p
        if start is not None:
            if re.search(r"^\s*\[\d+\]", t, re.M):
                end = p
            elif p > start:
                break
    if not start:
        print("(--png: could not find a 'References' heading)\n")
        return
    run(["pdftoppm", "-f", str(start), "-l", str(end or start), "-r", "110", "-png", pdf, os.path.join(out, "refs")], out)
    pngs = sorted(f for f in os.listdir(out) if f.startswith("refs") and f.endswith(".png"))
    print("## Reference pages rendered (pages %d–%d)\n" % (start, end or start))
    for f in pngs:
        print("- " + os.path.join(out, f))
    print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--out", help="build directory (default: a fresh temp dir; avoid shared paths)")
    ap.add_argument("--engine", default="auto", choices=["auto", "latexmk", "pdflatex", "tectonic"])
    ap.add_argument("--png", action="store_true", help="render the reference pages to PNG")
    ap.add_argument("--bib-only", action="store_true", help="skip the full build; run BibTeX on the cited keys only")
    args = ap.parse_args()
    main_tex, bibs, style = find_project(args.project)
    bibs = [b for b in bibs if os.path.exists(b)]
    out = os.path.abspath(args.out) if args.out else tempfile.mkdtemp(prefix="polish-build-")
    os.makedirs(out, exist_ok=True)
    engine = pick_engine(args.engine)

    print("# Build check\n")
    print("- Build directory: %s" % out)
    if not args.bib_only:
        rc, console, stem = full_build(main_tex, out, engine)
        pdf_ok = os.path.exists(stem + ".pdf") and rc == 0
        print("- Full build with %s: %s" % (engine, "OK" if pdf_ok else "FAILED (exit %d)" % rc))
        if os.path.exists(stem + ".pdf") and shutil.which("pdfinfo"):
            _, o = run(["pdfinfo", stem + ".pdf"], out)
            m = re.search(r"Pages:\s+(\d+)", o)
            print("- PDF: %s%s" % (stem + ".pdf", " (%s pages)" % m.group(1) if m else ""))
        if engine == "tectonic":
            print("- Note: Tectonic ≠ Overleaf pdfLaTeX (layout differences; @string values lose spaces in its BibTeX).")
        if pdf_ok:
            print()
            report_blg(stem)
            report_log(stem)
            if args.png:
                render_refs(stem, out)
            return
        print("- First error: %s" % first_error(console, stem))
        print("- This is often an environment mismatch (e.g., a project-local acmart.cls newer than the local TeX bundle),"
              " not a problem in the paper. Falling back to a bibliography-only check.\n")
    rc, console, stem, how = bib_only(main_tex, bibs, style, out, engine)
    print("## Bibliography-only check (%s, cited keys only, project .bst)\n" % how)
    if not os.path.exists(stem + ".blg"):
        print("- BibTeX did not run: %s\n" % first_error(console, stem))
        return
    report_blg(stem, "BibTeX warnings (bibliography-only)")


if __name__ == "__main__":
    main()
