# research-skills

[Claude Code](https://code.claude.com) skills for academic research work, starting with HCI papers. All of them ship as one plugin, `research-skills`, so after installing you invoke each skill as `research-skills:<skill>`. Claude also picks the right skill on its own from what you ask.

## Skills

| Skill | What it does | Status |
|---|---|---|
| [`polish-hci-manuscript`](skills/polish-hci-manuscript/README.md) | Final-touch proofreading of HCI LaTeX manuscripts (ACM `acmart`; CHI, CSCW, UIST, …) for submissions and camera-ready versions. The **bibliography** module audits `.bib` files, cross-checks every DOI, fills in missing fields from checked sources, and verifies the build. It polishes how works are cited, never which works are cited. | v0.3 — bibliography module ready; more modules planned |

## Install

From a terminal:

```
claude plugin install research-skills --marketplace yghokim/research-skills
```

Or inside Claude Code:

```
/plugin marketplace add yghokim/research-skills
/plugin install research-skills@research-skills
```

Or with the install script, which also updates an existing install and cleans up the plugin's earlier name:

```
curl -fsSL https://raw.githubusercontent.com/yghokim/research-skills/main/install.sh | bash
```

The script takes these options: `bash -s -- --manual` copies the skills into `~/.claude/skills` instead of installing the plugin, `--uninstall` removes the plugin, and `--dry-run` only prints what it would do.

Either way the plugin is installed for your user, so it works in every project. Start a new session, or run `/reload-plugins`, to load it.

**Update:** `claude plugin marketplace update research-skills && claude plugin update research-skills@research-skills`, or run the script again.

**Uninstall:** `claude plugin uninstall research-skills@research-skills && claude plugin marketplace remove research-skills`

**Without the plugin:** copy a single skill folder from `skills/` into `~/.claude/skills/`. It is then invoked without the namespace, e.g. `/polish-hci-manuscript`.

**On claude.ai:** zip a skill folder (the folder itself at the top of the zip) and upload it under Settings → Skills. Parts that need your files or the network, such as git repositories, DOI lookups, and local builds, may be limited there.

### Moving from the earlier `polish-hci-manuscript` plugin

The plugin was renamed from `polish-hci-manuscript` to `research-skills`. If you installed the old one, remove it first:

```
claude plugin uninstall polish-hci-manuscript@polish-hci-manuscript
claude plugin marketplace remove polish-hci-manuscript
claude plugin install research-skills --marketplace yghokim/research-skills
```

## Principles shared by the skills

- **Report first, change on approval.** Each skill starts with a read-only audit and asks before making choices that belong to the authors.
- **No invented facts.** Every value a skill adds comes from a source it actually checked, and anything unverifiable is left for you.
- **Respect the scholarship.** The skills polish presentation. They don't decide what to cite, claim, or conclude.
- **Respect the repository.** They pull before editing, keep build files out of the repo, and never commit or push unless you ask. This matters for Overleaf-synced repos shared with co-authors.

## Repository layout

```
.claude-plugin/
  marketplace.json      # this repo is a plugin marketplace…
  plugin.json           # …and the plugin itself (name: research-skills)
skills/
  <skill>/
    SKILL.md            # entry point Claude reads
    README.md           # human-facing documentation
    checks/  scripts/   # modules and helper scripts (Python standard library only)
    evals/              # test cases for `claude plugin eval`
```

To add a skill, create `skills/<name>/SKILL.md` (with `name` and `description` frontmatter) and a README. Add a row to the table above, and bump `version` in `.claude-plugin/plugin.json` so that installed copies update.

## License

MIT
