# polish-hci-manuscript

Part of [research-skills](../../README.md). A [Claude Code](https://code.claude.com) skill that gives HCI papers their final touch: LaTeX manuscripts for ACM venues such as CHI, CSCW, UIST, DIS, and IUI (the `acmart` class), whether you are submitting or preparing the camera-ready version.

The work is split into modules. The first one, **bibliography**, is ready.

## What the bibliography module does

It goes through your `.bib` files the way a careful co-author would before the deadline:

1. **Audit (read-only).** Opens with a summary table: category, entries affected, examples, and the action needed (*must fix*, *fix*, *decide*, *complete*, *review*). Then it lists every issue with `file:line`, and changes nothing until you approve:
   - inconsistent title capitalization (sentence case vs. Title Case), trailing periods, broken quotes
   - author names: missing periods after initials, run-together initials from Google Scholar (`Kelly AM`), organization authors that BibTeX splits at "and", lists truncated with `others`, the same person spelled differently across entries
   - venue names in lower case, missing publisher/address (the source of most BibTeX warnings)
   - `\cite` keys that differ from the bib key only in letter case
   - **data errors found through the DOI**: wrong years, dropped co-authors, wrong pages
   - arXiv preprints that have since been published, and missing DOIs (with a STRONG/CHECK confidence rating)
2. **Fix** what you approve, keeping the rest of the file untouched.
3. **Verify** every DOI against its registered metadata (Crossref, or doi.org for DataCite DOIs such as arXiv).
4. **Build** the paper in a temp directory, summarize the BibTeX warnings, and render the reference pages so you can look at them. If the local TeX installation cannot build the project (for example, a project-local `acmart.cls` that is newer than the local TeX), it falls back to a bibliography-only check.

Ground rules the skill follows:

- It polishes **how** works are cited, never **which** works are cited. It does not recommend, add, or remove references.
- It never invents bibliographic facts. Every added value comes from a source it actually checked, and anything it could not verify is left for you.
- It asks before making style decisions, and it never commits or pushes unless you ask. This matters when the paper lives in a git repository shared with co-authors, such as an Overleaf git sync.

## Install

Install the [research-skills](../../README.md#install) plugin, which includes this skill. To install only this skill, copy this folder to `~/.claude/skills/polish-hci-manuscript/`.

## Use

Just ask, in any language. For example:

- "Check the references of the paper in this folder. Only show me the list for now."
- "Clean up references.bib: sentence-case titles, periods after initials. Cross-check the DOIs and build the PDF. Don't commit."
- "Why are there so many BibTeX warnings?"

You can also invoke it directly: `/research-skills:polish-hci-manuscript` when installed as a plugin, or `/polish-hci-manuscript` when copied in by hand.

## Requirements

- Python 3.8+ (standard library only).
- Internet access for DOI checks. The scripts query `api.crossref.org`, `doi.org`, and `api.semanticscholar.org` with titles, author surnames, and DOIs from your bibliography. If you set `CROSSREF_MAILTO=you@example.org`, Crossref serves requests from its faster "polite" pool. Nothing else is sent.
- Optional, for the build check: `latexmk` or `pdflatex` (closest to Overleaf), or [Tectonic](https://tectonic-typesetting.github.io) (`brew install tectonic`). Install poppler (`pdftotext`, `pdftoppm`) to render the reference pages.
- Optional: [Claude in Chrome](https://code.claude.com/docs/en/chrome) (`claude --chrome` or `/chrome`). When a publisher site blocks scripts, the skill reads that page through your browser, only for the few pages that need confirming.

The scripts in `scripts/` also work on their own:

```
python3 audit_bib.py <project-dir>                     # read-only audit
python3 crossref_check.py <project-dir> --verify --find-dois --preprints
python3 fix_names.py <project-dir> --dot-initials      # dry run; add --write to apply
python3 build_check.py <project-dir> --png
```

## Scope and roadmap

- Tuned for `acmart` with `ACM-Reference-Format.bst`. It prints titles and names exactly as written, so consistency has to live in the `.bib`. With other styles the audit still works, and it tells you what to check differently.
- Planned modules: LaTeX/TAPS compatibility (for example, hyperref versions on TeX Live 2025), figure and table alt text (`\Description`), and wording checks.

## Tests

`evals/` contains test cases built on a synthetic paper whose references are real, public works with errors planted on purpose. Run them from the repository root with `claude plugin eval . --scaffold --allow-tools Write,Edit,Bash`. These are real model runs and are billed.
