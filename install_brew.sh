#!/usr/bin/env bash
# Provision Homebrew and the packages used by macOS setup.
# BREW_FORMULAE can override the default media formulae.

[[ "$(uname)" == "Darwin" ]] || exit 0

log() {
  local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "$msg"
  echo "$msg" >> "$HOME/log.txt"
}

brew_bin() {
  local candidate
  for candidate in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    [[ -x "$candidate" ]] && { echo "$candidate"; return 0; }
  done
  command -v brew
}

BREW="$(brew_bin)"
if [[ -z "$BREW" ]]; then
  log "🍺 Homebrew not found — running the official installer"
  if ! installer="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || [[ -z "$installer" ]]; then
    log "❌ Could not download the Homebrew installer"
    exit 1
  fi
  # Upstream detects whether stdin is a terminal. Leave it attached so a
  # first-time install from Terminal can request administrator authorization.
  if ! /bin/bash -c "$installer"; then
    log "❌ Homebrew installation failed. If administrator access is required, rerun setup from Terminal."
    exit 1
  fi
  BREW="$(brew_bin)"
  if [[ -z "$BREW" ]]; then
    log "❌ Homebrew installer finished, but brew could not be located"
    exit 1
  fi
  log "🍺 Homebrew installed at $BREW"
fi

shellenv="$("$BREW" shellenv)" && eval "$shellenv" || exit 1
HOMEBREW_PREFIX="$("$BREW" --prefix)" || exit 1
export HOMEBREW_NO_AUTO_UPDATE=1

DOTFILES_DIR="$(cd "$(dirname "$0")" && pwd -P)"
. "$DOTFILES_DIR/src/carter/role.sh"
CARTER_SERVER=0
dotfiles_is_carter && CARTER_SERVER=1
. "$DOTFILES_DIR/src/lib/resolve-binary.sh"
has_node_tools() {
  local binary path
  for binary in node npm npx; do
    path="$(resolve_binary "$binary" 2>/dev/null)" && [[ -x "$path" ]] || return 1
  done
}

has_op_cli() {
  # Match the official CLI paths the broker uses even when PATH has our wrapper.
  [[ -x /opt/homebrew/bin/op || -x /usr/local/bin/op ]]
}

has_op_app() {
  [[ -d /Applications/1Password.app || -d "$HOME/Applications/1Password.app" ]]
}

has_ghostty() {
  [[ -x /Applications/Ghostty.app/Contents/MacOS/ghostty ||
     -x "$HOME/Applications/Ghostty.app/Contents/MacOS/ghostty" ]]
}

has_karabiner() {
  [[ -d /Applications/Karabiner-Elements.app || -d "$HOME/Applications/Karabiner-Elements.app" ]]
}

# The package can start Karabiner's agents, which create a default config
# when none exists. Put the repo link in place before running the package.
# Karabiner is required on Carter too: Taylor keeps his custom maintenance UI.
/bin/sh "$DOTFILES_DIR/src/karabiner/install.sh" || exit 1

FORMULAE=(libtiff webp ffmpeg imagemagick chafa poppler mdcat)
[[ "$CARTER_SERVER" == 1 ]] && FORMULAE=()
[[ -n "$BREW_FORMULAE" ]] && read -r -a FORMULAE <<< "$BREW_FORMULAE"
grep -Fxq 'python@3.13' < <(printf '%s\n' "${FORMULAE[@]}") || FORMULAE+=(python@3.13)
if ! has_node_tools; then
  grep -Fxq node < <(printf '%s\n' "${FORMULAE[@]}") || FORMULAE+=(node)
fi
if ! resolve_binary gh >/dev/null 2>&1; then
  grep -Fxq gh < <(printf '%s\n' "${FORMULAE[@]}") || FORMULAE+=(gh)
fi

installed="$("$BREW" list --formula)" || exit 1
missing=()
for formula in "${FORMULAE[@]}"; do
  grep -Fxq -- "$formula" <<< "$installed" || missing+=("$formula")
done

if [[ ${#missing[@]} -gt 0 ]] || ! has_op_cli || ! has_op_app || ! has_karabiner ||
   { [[ "$CARTER_SERVER" == 0 ]] && ! has_ghostty; }; then
  log "  🔄 brew update…"
  "$BREW" update || log "  ⚠️  brew update failed — trying the current package metadata"
fi

failed=0
for formula in "${missing[@]}"; do
  if "$BREW" install --formula "$formula"; then
    log "  ✅ Installed $formula"
  else
    log "  ❌ Failed to install $formula"
    failed=1
  fi
done

if ! has_op_cli; then
  if "$BREW" install --cask 1password-cli && has_op_cli; then
    log "  ✅ Installed the 1Password CLI"
  else
    log "  ❌ 1Password CLI unavailable at /opt/homebrew/bin/op or /usr/local/bin/op"
    failed=1
  fi
fi

if ! has_op_app; then
  if "$BREW" install --cask 1password && has_op_app; then
    log "  ✅ Installed the 1Password desktop app"
  else
    log "  ❌ Could not install the 1Password desktop app"
    failed=1
  fi
fi

if [[ "$CARTER_SERVER" == 0 ]] && ! has_ghostty; then
  if "$BREW" install --cask ghostty && has_ghostty; then
    log "  ✅ Installed Ghostty"
  else
    log "  ❌ Could not install Ghostty"
    failed=1
  fi
fi

if ! has_karabiner; then
  if "$BREW" install --cask karabiner-elements && has_karabiner; then
    log "  ✅ Installed Karabiner-Elements. Follow its macOS permission prompts to enable remapping."
  else
    log "  ❌ Could not install Karabiner-Elements"
    failed=1
  fi
fi

# Relink installed kegs that are missing their Homebrew links. Custom
# BREW_FORMULAE entries can be keg-only, so a link refusal is advisory.
for formula in "${FORMULAE[@]}"; do
  [[ -d "$HOMEBREW_PREFIX/Cellar/$formula" ]] || continue
  [[ -e "$HOMEBREW_PREFIX/var/homebrew/linked/$formula" ]] && continue
  if "$BREW" link --overwrite "$formula"; then
    log "  🔗 Linked $formula into $HOMEBREW_PREFIX"
  else
    log "  ⚠️  $formula is installed but could not be linked"
  fi
done

if ! has_node_tools; then
  log "  ❌ Node.js, npm, and npx must all be available after package setup"
  failed=1
fi

exit "$failed"
