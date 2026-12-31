---
name: polish-hci-manuscript
description: Final-touch proofreading of LaTeX manuscripts for HCI venues (ACM acmart papers for CHI, CSCW, UIST, DIS, IUI, and similar), for both submissions and camera-ready versions. Currently covers the bibliography in depth. It audits .bib files for inconsistent title capitalization, author-name formatting (middle-initial periods, initials run together, organization authors, truncated "others" lists), venue-name casing, arXiv preprints that have since been published, missing DOIs, and the missing publisher/address fields behind BibTeX warnings. It then fixes them with the user, cross-checks every DOI against the registered metadata, and rebuilds the PDF to confirm. Use this skill whenever the user is preparing a paper for submission or camera-ready, or asks to check, clean up, proofread, or make the references, bibliography, .bib file, or citations consistent. Also use it when they mention BibTeX warnings, TAPS, or ACM reference formatting, even if they just say "check the references".
---

# Polish an HCI manuscript

This skill gives a paper its final touch before it leaves the authors' hands: a submission, or the camera-ready version for the ACM Digital Library. The work is split into modules. Read only the module you need.

| Module | File | Status |
|---|---|---|
| Bibliography (references, .bib, citations) | `checks/bibliography.md` | Ready |
| LaTeX/TAPS compatibility, alt text, wording | — | Not written yet; use general judgment and say so |

## How to work with the author

These habits matter more than any single check. A paper is the authors' work, and the source often lives in a git repository that co-authors also edit. Overleaf git sync is common.

- **Report before you change.** Begin each module with a read-only audit. Show the findings as a list grouped by category, with `file:line` for each item. Then ask which fixes to apply. Some choices belong to the authors: sentence case or Title Case, whether proceedings names include the year, whether to keep a borderline piece of information. Ask about those instead of deciding.
- **Polish how works are cited, never which works are cited.**
  - Do not recommend, add, or remove references. Do not swap a reference for a "better" one.
  - Do not suggest that a claim needs more or different citations.
  - Choosing what to cite is the authors' scholarly decision, and after acceptance it is a content change that camera-ready rules restrict.
  - Allowed: replacing a preprint with the published version *of the same work*, and fixing a citation key so it resolves (for example, a letter-case mismatch).
  - Ask first: merging two entries that are the same work under different keys, and deleting uncited entries. BibTeX ignores uncited entries anyway, so leaving them is harmless.
  - If you notice something that looks like a citation problem (a claim that a reference doesn't seem to support, a retracted paper), mention it to the user and leave the decision to them.
- **Never invent bibliographic facts.** Every value you add needs a source you actually checked: DOI metadata, the publisher page, or a library catalog. If you cannot verify something, leave it out, keep the warning, and tell the user. A missing city is better than a wrong one. When a site blocks scripts, a connected browser (Claude in Chrome) can often read the page. `checks/bibliography.md` §7 says when and how to use it, and what to tell the user when no browser is connected.
- **Keep edits minimal and local.** Change only the field values involved. Keep the file's formatting, field order, and comments.
- **Respect the repository.** If the project is a git repo, run `git pull --ff-only` before you read or edit, because co-authors may have pushed. Commit or push only when the user asks. Keep build outputs and scratch copies out of the repo, and out of any folder that other runs or tools share. Let `build_check.py` make its own fresh temp directory (its default), so that builds never overwrite each other.
- **Verify, then report plainly.** After editing, rerun the audit and the build. In your final message, say what changed, what you checked and how, and what is still open.

## Scripts

All scripts live in `scripts/`, use only the Python standard library, and never edit anything unless asked to (`fix_names.py --write`). Each takes the project directory or the main `.tex` file. They find the `.bib` files in `\bibliography{...}` order and the cited keys by following `\input`/`\include` from the main file.

| Script | Purpose |
|---|---|
| `audit_bib.py` | Read-only audit, Markdown report by category |
| `crossref_check.py` | `--verify` compares with DOI metadata. `--find-dois` suggests missing DOIs and rates each one STRONG or CHECK by comparing authors, year, venue, pages, and record type. `--preprints` looks for published versions |
| `fix_names.py` | Dry-run or `--write` for initial periods and bracing organization authors |
| `build_check.py` | Builds in a fresh temp dir with latexmk, pdflatex, or tectonic. Summarizes BibTeX/LaTeX warnings. `--png` renders the reference pages. If the full build fails for environment reasons, it falls back on its own to a BibTeX-only check of the cited keys |

Run them as `python3 <skill-dir>/scripts/<script>.py <project>`. Network-using scripts cache responses in the system temp directory. If the user wants Crossref's faster "polite" pool, they can set `CROSSREF_MAILTO`. Do not put their email in a request otherwise.

## Bibliography module at a glance

1. Audit (read-only): run `audit_bib.py` and `crossref_check.py --verify --preprints --find-dois`, so that data errors such as wrong years or dropped co-authors appear in the first list together with the formatting issues.
   - Rely on the scripts' comparisons instead of checking every candidate by hand. STRONG DOI candidates can be listed as they are. Look into CHECK items only, and only far enough to say what differs. Full checking happens after the fix, when `--verify` compares every field of every added DOI.
   - Present the findings: a summary table by category first (template in `checks/bibliography.md` §10), then the details. Ask about style choices.
2. Fix what the user approves. Use `fix_names.py` for mechanical name fixes. Edit by hand for titles and venues.
3. Run `crossref_check.py --verify` again. Confirm every remaining difference on the publisher page before acting on it, because the registered metadata itself is sometimes wrong.
4. Run `build_check.py --png`. Clear the BibTeX warnings, look at the rendered reference pages, and report. Open the report with a before/after table.

Read `checks/bibliography.md` before starting. It explains the conventions, how ACM-Reference-Format prints each field, and the traps that made earlier runs go wrong.
