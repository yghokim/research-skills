#!/usr/bin/env bash
# Install (or update) the research-skills plugin for Claude Code.
#
#   curl -fsSL https://raw.githubusercontent.com/yghokim/research-skills/main/install.sh | bash
#
# Options (pass after `bash -s --`, e.g. `... | bash -s -- --manual`):
#   --manual      copy the skills into ~/.claude/skills instead of installing the plugin
#   --uninstall   remove the plugin and its marketplace (manual copies are listed, not deleted)
#   --dry-run     print what would run, change nothing
#   -h, --help    show this help
#
# Running it again updates an existing install. It also removes the plugin's
# earlier name (polish-hci-manuscript) if that is still configured.

set -euo pipefail

REPO="yghokim/research-skills"
PLUGIN="research-skills"
MARKETPLACE="research-skills"
OLD_MARKETPLACE="polish-hci-manuscript"
SKILLS_DIR="${HOME}/.claude/skills"

usage() {
  cat <<'USAGE'
Install (or update) the research-skills plugin for Claude Code.

  curl -fsSL https://raw.githubusercontent.com/yghokim/research-skills/main/install.sh | bash

Options (pass after `bash -s --`, e.g. `... | bash -s -- --manual`):
  --manual      copy the skills into ~/.claude/skills instead of installing the plugin
  --uninstall   remove the plugin and its marketplace (manual copies are listed, not deleted)
  --dry-run     print what would run, change nothing
  -h, --help    show this help
USAGE
}

MODE="plugin"
DRY=0
for arg in "$@"; do
  case "$arg" in
    --manual) MODE="manual" ;;
    --uninstall) MODE="uninstall" ;;
    --dry-run) DRY=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
run()  { say "+ $*"; if [ "$DRY" -eq 0 ]; then "$@"; fi; }

need_claude() {
  command -v claude >/dev/null 2>&1 || die "Claude Code ('claude') was not found on PATH.
Install it first (https://code.claude.com), then run this script again.
Or use --manual to copy the skills into ${SKILLS_DIR}."
}

check_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    warn "python3 was not found. The skills' helper scripts need Python 3.8+."
  fi
}

plugin_installed()      { claude plugin list --json 2>/dev/null | grep -q "\"id\": \"${PLUGIN}@${MARKETPLACE}\""; }
marketplace_present()   { claude plugin marketplace list --json 2>/dev/null | grep -q "\"name\": \"$1\""; }

remove_old_name() {
  if marketplace_present "$OLD_MARKETPLACE"; then
    say "Removing the plugin's earlier name (${OLD_MARKETPLACE})…"
    run claude plugin uninstall "polish-hci-manuscript@${OLD_MARKETPLACE}" || true
    run claude plugin marketplace remove "$OLD_MARKETPLACE" || true
  fi
}

install_plugin() {
  need_claude
  check_python
  remove_old_name
  if plugin_installed; then
    say "research-skills is already installed; updating…"
    run claude plugin marketplace update "$MARKETPLACE"
    run claude plugin update "${PLUGIN}@${MARKETPLACE}"
  elif claude plugin install --help 2>/dev/null | grep -q -- '--marketplace'; then
    run claude plugin install "$PLUGIN" --marketplace "$REPO"
  else
    marketplace_present "$MARKETPLACE" || run claude plugin marketplace add "$REPO"
    run claude plugin install "${PLUGIN}@${MARKETPLACE}"
  fi
  say ""
  say "Done. Start a new Claude Code session (or run /reload-plugins) to load the skills."
  say "Skills appear as research-skills:<skill>, e.g. /research-skills:polish-hci-manuscript."
  say "Update later by running this script again, or: claude plugin marketplace update ${MARKETPLACE}"
}

install_manual() {
  check_python
  command -v curl >/dev/null 2>&1 || die "curl is required for --manual."
  command -v tar  >/dev/null 2>&1 || die "tar is required for --manual."
  if command -v claude >/dev/null 2>&1 && plugin_installed; then
    warn "The research-skills plugin is also installed; the skills would load twice. Consider --uninstall first."
  fi
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  say "Downloading ${REPO}…"
  if [ "$DRY" -eq 0 ]; then
    curl -fsSL "https://codeload.github.com/${REPO}/tar.gz/refs/heads/main" | tar -xz -C "$tmp"
  fi
  src="$(find "$tmp" -maxdepth 2 -type d -name skills | head -n 1 || true)"
  if [ "$DRY" -eq 1 ]; then
    say "+ copy skills/<each skill> to ${SKILLS_DIR}/<skill> (without evals/)"
    return
  fi
  [ -n "$src" ] || die "Could not find the skills/ folder in the download."
  mkdir -p "$SKILLS_DIR"
  for dir in "$src"/*/; do
    name="$(basename "$dir")"
    dest="${SKILLS_DIR}/${name}"
    if [ -e "$dest" ]; then
      backup="${dest}.bak-$(date +%Y%m%d%H%M%S)"
      say "Backing up the existing ${dest} to ${backup}"
      mv "$dest" "$backup"
    fi
    mkdir -p "$dest"
    (cd "$dir" && tar --exclude='./evals' --exclude='__pycache__' -cf - .) | (cd "$dest" && tar -xf -)
    say "Installed ${name} → ${dest}"
  done
  say ""
  say "Done. Start a new Claude Code session to load the skills (invoked without a namespace, e.g. /polish-hci-manuscript)."
}

uninstall_all() {
  need_claude
  if plugin_installed; then
    run claude plugin uninstall "${PLUGIN}@${MARKETPLACE}"
  else
    say "The research-skills plugin is not installed."
  fi
  if marketplace_present "$MARKETPLACE"; then
    run claude plugin marketplace remove "$MARKETPLACE"
  fi
  remove_old_name
  for name in polish-hci-manuscript; do
    if [ -d "${SKILLS_DIR}/${name}" ]; then
      say "A manual copy remains at ${SKILLS_DIR}/${name}; delete it yourself if you no longer need it."
    fi
  done
}

case "$MODE" in
  plugin) install_plugin ;;
  manual) install_manual ;;
  uninstall) uninstall_all ;;
esac
