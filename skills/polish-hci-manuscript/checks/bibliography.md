# Bibliography module

## Contents

1. Workflow
2. How ACM-Reference-Format prints things (and why it matters)
3. Titles
4. Author names
5. Venue names and publishers
6. Preprints
7. Missing DOIs and DOI cross-checking
8. Web pages, software, and other @misc entries
9. Building and BibTeX warnings
10. Reporting

---

## 1. Workflow

Scope reminder: this module changes how references are written, never which works are cited. Don't recommend, add, or remove references (see SKILL.md, "Polish how works are cited, never which works are cited").

The user usually wants to see the problems first, decide, and only then have things changed. Follow these steps in order.

1. **Prepare.** If the project is a git repo, run `git pull --ff-only`. Find the main file. `audit_bib.py` reports it, along with the `.bib` files in the order BibTeX reads them and the bibliography style.
2. **Audit (read-only).**
   - Run `python3 scripts/audit_bib.py <project>` for formatting and consistency.
   - Run `python3 scripts/crossref_check.py <project> --verify --preprints --find-dois` for data errors: wrong years, dropped or extra authors, wrong pages, published versions of preprints, and missing DOIs. It is read-only and takes about a minute per 50 DOIs, with results cached.
   - Open the response with **one summary table** that merges both scripts' summaries (§10 has the template). Order the rows by action: must fix, then data errors, fix, decide, complete, review.
   - Below the table, give the details grouped by the same categories, each item with its key and `file:line`. Keep them scannable: when one category has many similar items, give the count, show the pattern once, and list the keys.
3. **Ask** about choices that are the authors' to make:
   - Title convention. Default to the majority style.
   - Initials with or without periods. Periods are the ACM Digital Library convention.
   - Whether proceedings names include the year. Keep whatever the paper already does consistently.
   - Anything whose source is weak.
4. **Fix** what was approved.
   - Use `fix_names.py --dot-initials` (dry run first, then `--write`) and `--brace KEY` for organizations.
   - Edit titles, venues, and missing fields by hand. Every added value needs a checked source (§7).
5. **Verify.**
   - Rerun `crossref_check.py <project> --verify`. Every remaining difference should be either fixed or explained (§7). Correct the bib only when the publisher page confirms the registered metadata.
   - Then rerun `audit_bib.py` to confirm that the categories you fixed are empty or contain only intended exceptions.
6. **Build.** Run `build_check.py <project> --png`. Read the BibTeX warnings, the undefined citations, and the rendered reference pages (§9).
7. **Report** (§10). Commit only if asked.

## 2. How ACM-Reference-Format prints things

Know what the style does before deciding what to fix. These behaviors hold for the `ACM-Reference-Format.bst` that ships with acmart. If the paper uses another style, check its behavior first: the audit prints a note when it does.

- **Titles are printed as written.** The bst does not change case: its `change.case$` calls on titles are commented out. Consistency therefore has to be in the `.bib`. Brace-protecting proper nouns is harmless but not needed. A style such as `plainnat` lowercases titles; there, proper nouns *must* be braced.
- **Given names are printed in full, exactly as written** (`{ff }{vv }{ll}{, jj}`). So `Gray, Carol A` prints "Carol A Gray" and `Kincaid, J. Peter` prints "J. Peter Kincaid". Mixed periods are visible in the output.
- **DOIs:** `https://doi.org/` and `http://dx.doi.org/` prefixes are stripped automatically. A DOI stored as a URL is cosmetic under this style.
- **Publisher and address:** for `@inproceedings`, `@book`, and `@incollection`, a missing `publisher` or `address` produces a BibTeX warning. Nothing is printed in its place. `organization` is not a substitute for `publisher`.
- **arXiv:** `@misc` with `eprint`, `archivePrefix={arXiv}`, and `primaryClass` prints `arXiv:2502.11242 [cs.CY]` with a link. An `@article` with `journal={arXiv preprint ...}` triggers "no number and no volume" and "page numbers missing" warnings.
- **`numpages`** prints "N pages" when there are no page numbers.
- **A non-numeric `year`** such as `n.d.` prints with a doubled period ("n.d.."). Find the real year (§8).
- **`location` and `series`** print "(Barcelona, Spain) (CHI '26)" after the proceedings title. Use them on all proceedings or on none.

## 3. Titles

**Pick one convention.** Use the majority style unless the authors prefer otherwise.

- **Sentence case:** capitalize the first word, the first word after a colon, question mark, exclamation mark, or em dash, proper nouns, acronyms, and system/product names (AACessTalk, ExpressiBall, FlashCam, GenAI, Oak Story).
- **Title Case:** capitalize the major words and keep the short function words lowercase.

Common problems:

- **Google Scholar BibTeX** gives sentence case, while ACM DL and publisher exports give Title Case. Mixed sources lead to mixed styles.
- **Lowercase after a colon** ("…cues: impact of…") when most entries capitalize it.
- **Trailing periods** copied from APA PsycNet ("…with autism.").
- **Proper nouns lowercased** in sentence case ("the expressiball" → "the ExpressiBall"). Check the registered title; `crossref_check.py` shows it when it differs.
- **Common nouns capitalized** in a sentence-case title ("Autism Spectrum Disorder" → "autism spectrum disorder").
- **Quotes**
  - Missing opening quote: `You have to … patterns": …`
  - Missing space: `'Moments of Interaction'with`
  - Straight `"` used where typographic quotes are meant
  - Use one quoting style consistently: Unicode “ ” ‘ ’, or LaTeX ``` `` '' ```.

`audit_bib.py` lists "capitalized mid-title words" for review. Most are proper nouns and should stay; fix only the ones that are not.

## 4. Author names

- **Initials.** Choose periods or no periods and apply it everywhere. ACM DL uses periods ("Carol A. Gray").
  - Google Scholar exports drop periods and run initials together: `Edwards, Kelly AM`. BibTeX then treats `AM` as one given name and prints "Kelly AM Edwards". Write `Kelly A. M.` instead.
  - `fix_names.py --dot-initials` does both for names in `Last, First` order.
- **The same person written differently across entries.** For example, "Sabrina E. B. Schuck" in one entry and "Sabrina Schuck" in another, "Yee-Jin" vs "Yee Jin", or "Doeun" vs "Do Eun". `audit_bib.py` groups these under "Same person, different spellings".
  - Use the fullest form that the person actually publishes under; the DOI metadata of their papers is the best guide.
  - Romanized Korean, Chinese, and similar names vary in spacing and hyphenation (SoHyun / So Hyun / So-Hyun). Follow how the person writes it.
  - A shared surname and initial can also be two different people. The script flags only compatible forms, but confirm before merging spellings.
- **Initials-only given names** are fine when that is how the person publishes ("R. Peter Hobson", "J. Peter Kincaid"). Check before expanding a name.
- **`First Last` order with multi-word surnames** misparses: `John D Van Horn` gets the last name "Horn". Write `Van Horn, John D.`. The printed name usually looks the same, but sorting and labels use the parsed last name.
- **Particles:** `Houting, Jacquiline den` → `den Houting, Jacquiline`. Same for dos, van, von, de, etc. Keep the same form within an entry: `dos Santos, Gabriel O.` next to `dos Santos, Jefersson A.`.
- **Organizations as authors** need double braces: `author = {{Korean Ministry of Health and Welfare}}`.
  - Without them, the word "and" splits the name into two "people".
  - Other names get parsed as First/Last; "Google AI Edge Team" ends up with the last name "Team", which affects sorting.
- **Mononyms** (one-word names, e.g. "Kasiyati"): brace them (`{Kasiyati}`). They are easy to lose: a Google Scholar export dropped this author entirely, and only the DOI metadata showed the omission.
- **`others`** prints "et al." in the reference list. If the other entries list every author, fill in the full list from the DOI metadata.
- **Nicknames and stray quotes:** `Rao, Nanjie'Jimmy'` → `Rao, Nanjie ‘Jimmy’`. Use whatever form the registered metadata gives.
- **Accents:** LaTeX (`G{\"o}ster`) and UTF-8 (`Göster`) both work with modern LaTeX. Don't convert a whole file for consistency alone.

## 5. Venue names and publishers

- **Journal and proceedings names are proper names:** write them in their official title case even when titles use sentence case. Google Scholar lowercases them ("Journal of autism and developmental disorders").
- **Use the registered container title as a guide, not gospel.**
  - Crossref sometimes keeps a journal's *former* name (OTJR is listed as "Occupational Therapy Journal of Research").
  - It may also drop the year from proceedings titles: CHI '24 appears as "Proceedings of the CHI Conference on…".
  - Within the paper, keep one consistent pattern for the same venue. Ask the authors if unsure.
- **Abbreviations in parentheses** ("(TOCHI)") and suffixes such as ": MJM" are optional. Be consistent.
- **ACM proceedings:** `publisher = {Association for Computing Machinery}`, `address = {New York, NY, USA}` (what ACM DL exports). Make every ACM proceedings entry match.
- **IEEE:** `publisher = {IEEE}`, `address = {Piscataway, NJ, USA}`. Replace an `organization = {IEEE}` that stands in for the publisher.
- **Books:** take the publisher name and city from a library catalog as they were *at the time of publication*.
  - Publishers get renamed: Gagnon's *Power Cards* (2001) was published by "Autism Asperger Publishing Company", which later became "AAPC Publishing".
  - Useful sources: Open Library (`https://openlibrary.org/search.json?q=...`, `https://openlibrary.org/isbn/<isbn>.json`), library catalogs, and the publisher's page. When a catalog or publisher site blocks scripts, follow the browser fallback in §7.
- **No verifiable address:** leave the field empty, accept the warning, and say so. Don't use a conference venue city as the publisher's address unless the authors want it.

## 6. Preprints

- **Check whether a peer-reviewed version exists.** Use `crossref_check.py --preprints`, which queries Semantic Scholar and Crossref.
  - Semantic Scholar's public API is often rate-limited; if it fails, a web search for the exact title also works.
  - An SSRN, Research Square, or other `posted-content` record is another preprint, not a publication.
- **If it was published:** cite the published version. Do this only when it is the same work: same authors and essentially the same title and content. A follow-up paper or an extended journal version is a different work, so ask the authors instead. Take title, authors, venue, pages, and DOI from the DOI metadata, because titles often change between versions. Make sure the paper's claim still matches the published version.
- **If it was not:** keep it as a preprint. Under ACM style use `@misc` with `eprint`, `archivePrefix`, `primaryClass`, and the arXiv DOI (`10.48550/arXiv.<id>`). Keep the first version's year unless the authors cite a specific later version.

## 7. Missing DOIs and DOI cross-checking

**Missing DOIs:** `crossref_check.py --find-dois` searches by title and first author, then compares the best few hits with the bib entry. It checks first author, year (±1, against the issued, print, and online dates), venue, first page, volume, and record type.

- **STRONG:** title ≥ 0.95 and nothing differs. List these as they are; don't re-verify them one by one during the audit. After the DOIs are added, `--verify` compares every field anyway.
- **CHECK:** something differs, and the output says what. Typical causes:
  - A reprint or compendium chapter instead of the journal article (the record type or venue differs).
  - An online-first year.
  - The registry has the authors in the wrong order. One registry record put a co-author first; PubMed confirmed the bib's order.
  - A different paper with a similar title.
  - Look at the alternatives listed under the candidate before deciding.
- **NONE:** books, web pages, many workshops, and some regional venues simply have no DOI.

**Cross-checking:** `crossref_check.py --verify` compares title, authors, year, volume, issue, pages, and venue with the registered metadata. It uses Crossref, and doi.org content negotiation for DataCite DOIs such as arXiv's. Read every difference critically, because registered metadata is sometimes wrong. Known cases:

- **Missing co-authors in the registry:** one journal deposited only the first author, while the article page lists three.
- **Re-registered DOIs carry the migration year,** not the publication year: a 2009 article showed 2020 after its journal moved platforms. Keep the original year when volume and issue match.
- **Garbled names:** a 1975 report had "Fishburne, Jr." split into separate people.
- **Initials only:** "M. D." in the registry versus "Mike D." in the bib. Keep the fuller form.
- **Nicknames in parentheses:** "Rafael (Tico)". Normally leave them out.

To confirm a difference, open the DOI landing page and read its `citation_author`, `citation_title`, `citation_volume`, and similar `<meta>` tags. Try these in order:

1. **Fetch it directly.** `curl -sL https://doi.org/<doi>` with a browser-like User-Agent works on many publisher sites.
2. **When a site blocks scripts and a browser is connected, use the browser.** Sites such as ACM DL, some publisher portals, and some government sites answer scripts with HTTP 403 or 502, or with a CAPTCHA page. If browser tools are available (for example Claude in Chrome, whose tools start with `mcp__claude-in-chrome__`), open the DOI link in the browser and read the title, authors, year, venue, pages, and `citation_*` meta tags from the page.
   - Use the browser only for the few pages that actually need confirming: an unresolved difference, a value you are about to add, a web page's date. Don't use it to crawl every entry.
   - Only read. Don't sign in, accept prompts on the user's behalf, download files, or submit forms. If a login page or CAPTCHA appears, skip that page and tell the user.
   - The browser carries the user's own session (institutional access, cookies), so tell the user which pages you opened and why.
3. **When no browser is connected,** don't wait. Finish everything else. Then tell the user which entries could not be confirmed, with their URLs. Explain that turning on Claude in Chrome (start Claude Code with `claude --chrome`, or run `/chrome`) would let you check them, or that they can open the pages themselves. Keep those values marked as unverified, or leave them out.

If the page stays unreachable, say that you relied on the registry alone.

Follow the conventions in §3–§5 even when the registry differs. For example, keep sentence case even though Crossref returns Title Case. The cross-check normalizes case and punctuation for that reason.

## 8. Web pages, software, and other @misc entries

- **Titles of products and pages are names.** Leave their capitalization alone.
- **Year:** if the page shows no date, look for `datePublished` in its JSON-LD or the `article:published_time` meta tag. If the site blocks scripts, follow the browser fallback in §7. Mention `dateModified` if it is later than when the authors cited the page, so they can check that the content still supports the claim.
- **Access date:** add `lastaccessed` only if you know the real access date. Ask the authors; don't invent one.
- **Organization authors** need double braces here too.
- **`@string` macros** such as `retrieveddate` must be defined before first use, in the order of `\bibliography{a,b}`. Check *all* bib files before claiming a macro is undefined: definitions often sit at the top of the first file.

## 9. Building and BibTeX warnings

`build_check.py` builds into a temp directory and summarizes the results.

- Overleaf and TAPS use pdfLaTeX plus BibTeX from TeX Live; latexmk or pdflatex locally matches them best.
- **Tectonic is a fine fallback** (`brew install tectonic`), but it differs from Overleaf in three ways:
  - It is XeTeX-based, so line and page breaks shift slightly.
  - Its built-in BibTeX drops spaces inside `@string` values ("Retrieved Mar1,2026"). That is an engine artifact; don't "fix" the bib for it, and tell the user to confirm on Overleaf.
  - Its TeX bundle can be older than a project's own `acmart.cls`. For example, acmart v2.22 passes an `artifact` key that the bundle's graphicx doesn't know. The full build then fails for reasons unrelated to the paper.
- **When the full build fails**, `build_check.py` runs a bibliography-only check by itself: BibTeX on just the cited keys, with the project's `.bst` and `.bib` files. Those warnings are the ones that matter for the reference list. Report that the full build failed for environment reasons and that the user should confirm the PDF on Overleaf. Don't try to patch the class or the paper to make a local build succeed. `--bib-only` runs only that check.
- **Build directories:** let the script create its default fresh temp directory. A shared path such as a common scratch folder can mix up the logs of different runs.
- **Work through the warnings in order:**
  1. Undefined citations: missing keys, or a case mismatch between `\cite{postgresql}` and the key `PostgreSQL`.
  2. Duplicate keys. When two keys hold the same work, ask before merging them: merging means changing `\cite` commands in the text.
  3. "empty publisher/address" (§5).
  4. "no number and no volume" or "page numbers missing" (usually a preprint typed as `@article`, or a venue without pages; `numpages` helps).
- **Look at the rendered reference pages** (`--png` writes PNGs) for oddities the log won't show:
  - doubled periods
  - et al. where full lists are expected
  - a single entry with location/series when no other entry has them
  - stray braces or quotes

## 10. Reporting

Lead every report with a table, so the author sees the whole picture before the details. Write it in the user's language. Keep each cell short, and put long explanations in the details below.

**After the audit:**

| Category | Entries | What is wrong | Examples | Action |
|---|---|---|---|---|
| Cite keys | 1 | `\cite{postgresql}` vs key `PostgreSQL` | `PostgreSQL` | must fix |
| Data errors (DOI) | 2 | year 1993 → 1991; co-author missing | `weiser1991computer`, `amershi2019guidelines` | fix (confirmed) |
| Author names | 3 | run-together initials; organization split at "and" | `edwards2021…`, `cdc2024autism` | fix |
| Title case | 1 | Title Case in a sentence-case bib | `amershi2019guidelines` | decide |
| Publisher/address | 4 | causes BibTeX warnings | … | complete (sources found for 3) |

- Take the rows from the summary tables of `audit_bib.py` and `crossref_check.py --verify`, and add rows for preprints with published versions and for DOI candidates (STRONG/CHECK counts).
- Merge rows that are the same problem, and drop rows that don't apply.
- "Action" uses the same words as the script: *must fix* (output is wrong now), *fix* (mechanical), *decide* (the authors choose), *complete* (fill in from a checked source), *review* (usually fine).
- End the audit with the numbered questions for the authors.

**After fixing**, lead with a before/after table:

| Category | Fixed | Left open (why) |
|---|---|---|
| Data errors (DOI) | 2 | — |
| Publisher/address | 3 | 1 (city not verifiable) |
| BibTeX warnings | 9 → 0 | — |

Then cover:

- **What changed:** grouped by the same categories, with counts and representative examples. List every key for the less common fixes.
- **How it was verified:** the number of DOIs that matched, the differences resolved (and why the registry was overruled where it was), and the build result with the remaining warnings.
- **What is left for the authors:** unverifiable fields, style choices still open, and things to confirm on Overleaf.
- **Repository state:** no commit unless asked; files touched.
