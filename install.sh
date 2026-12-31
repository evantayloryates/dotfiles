#!/usr/bin/env bash
#
# Machine setup. Designed to be re-run at any time: every step below either
# converges to the same state or no-ops, and no step overwrites machine-local
# edits without first taking a backup.

log() {
  local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "$msg"
  echo "$msg" >> "$HOME/log.txt"
}

# Absolute path to this checkout — resolved once so every step below works the
# same whether install.sh was invoked by relative path, absolute path, or from
# another directory.
DOTFILES_DIR="$(cd "$(dirname "$0")" && pwd -P)"
. "$DOTFILES_DIR/src/carter/role.sh"
CARTER_SERVER=0
if dotfiles_is_carter; then
  CARTER_SERVER=1
  export DOTFILES_INSTALL_SMART_RECORD=0
fi

if [[ "$(uname)" == "Darwin" && "$EUID" -eq 0 ]]; then
  printf '%s\n' 'Run macOS setup as your logged-in user. Package installers request sudo when needed.' >&2
  exit 1
fi

if [[ "$(uname)" == "Darwin" ]]; then
  if [[ ! -d /Applications/ChatGPT.app && ! -d /Applications/Codex.app &&
        ! -d "$HOME/Applications/ChatGPT.app" && ! -d "$HOME/Applications/Codex.app" ]]; then
    log "❌ Install and open the ChatGPT or Codex desktop app before running macOS setup. It supplies the Codex CLI."
    exit 1
  fi
  log "Codex desktop app found"
  if [[ -d /Applications/1Password.app || -d "$HOME/Applications/1Password.app" ]]; then
    log "1Password desktop app found"
  else
    log "1Password desktop app is missing; Homebrew will install it"
  fi
fi

# Provision macOS dependencies before changing shell or desktop configuration.
bash "$DOTFILES_DIR/install_brew.sh" || exit 1
if [[ "$(uname)" == "Darwin" ]] && ! xcrun --find clang >/dev/null 2>&1; then
  log "❌ Xcode Command Line Tools are still unavailable. Finish the macOS installation prompt and rerun setup."
  exit 1
fi
if [[ "$(uname)" == "Darwin" ]]; then
  /bin/bash "$DOTFILES_DIR/install_runtime.sh" || exit 1
fi

# Confirm authentication before cloning or starting desktop setup.
bash "$DOTFILES_DIR/install_git.sh" || exit 1
if [[ "$(uname)" == "Darwin" ]]; then
  /bin/sh "$DOTFILES_DIR/src/codex/install.sh" --setup || exit 1
  export DOTFILES_GITHUB_PROTOCOL=https
fi

# Install zsh and configure auto-exec hooks
bash "$DOTFILES_DIR/install_zsh.sh"

# ~/dotfiles is the path every config here hardcodes (.zshrc, .zshenv, the
# LaunchAgents). Point it at this checkout when it isn't already. Never touch a
# real directory living there — only create the link or repoint a stale one.
if [[ "$DOTFILES_DIR" != "$HOME/dotfiles" ]]; then
  if [[ -L "$HOME/dotfiles" || ! -e "$HOME/dotfiles" ]]; then
    if [[ "$(readlink "$HOME/dotfiles" 2>/dev/null)" != "$DOTFILES_DIR" ]]; then
      ln -sfn "$DOTFILES_DIR" "$HOME/dotfiles"
      log "🔗 Linked ~/dotfiles → $DOTFILES_DIR"
    fi
  else
    log "⚠️  ~/dotfiles exists and is not a symlink — leaving it alone"
  fi
fi

# ~/.zshrc: the repo copy is a template, not a mirror. Once a dotfiles-managed
# ~/.zshrc is in place it stays — this machine's copy carries local additions
# (brew/bun/PATH lines; cf. .zshrc.local) that an unconditional `cp` would
# silently destroy on every re-run. Only install over a file that isn't ours,
# and back that one up first.
ZSHRC_DEST="$HOME/.zshrc"
if [[ ! -f "$ZSHRC_DEST" ]]; then
  cp "$DOTFILES_DIR/.zshrc" "$ZSHRC_DEST"
  log "📄 Installed ~/.zshrc from the dotfiles template"
elif grep -qF '$HOME/dotfiles/' "$ZSHRC_DEST"; then
  log "📄 ~/.zshrc already dotfiles-managed — leaving local edits intact"
else
  ZSHRC_BACKUP="$ZSHRC_DEST.pre-dotfiles.$(date '+%Y%m%d%H%M%S')"
  cp "$ZSHRC_DEST" "$ZSHRC_BACKUP"
  cp "$DOTFILES_DIR/.zshrc" "$ZSHRC_DEST"
  log "📄 Replaced unmanaged ~/.zshrc (backup: $ZSHRC_BACKUP)"
fi

# Ensure non-interactive shells (agents, scripts, `zsh -c`) load exported
# .env vars. ~/.zshenv is the only startup file sourced for every shell type.
# Append idempotently so we don't clobber existing ~/.zshenv content.
ZSHENV="$HOME/.zshenv"
ZSHENV_LINE='source "$HOME/dotfiles/src/exports/dotenv.sh"'
touch "$ZSHENV"
grep -qF "$ZSHENV_LINE" "$ZSHENV" || printf '\n# Load exported dotfiles env (.env) for ALL shells, incl. non-interactive\n%s\n' "$ZSHENV_LINE" >> "$ZSHENV"

if [[ "$(uname)" == "Darwin" ]]; then
  # Shell-independent op wrapper and its user LaunchAgents.
  bash "$DOTFILES_DIR/install_op_agent.sh" || exit 1
  /usr/bin/python3 -B "$DOTFILES_DIR/src/agent-auth/install.py" || exit 1
  /usr/bin/python3 -B "$DOTFILES_DIR/src/onepassword/sync-agent-guidance.py" || exit 1
  # Idempotent Tailscale install/enrollment, after the shared credential broker.
  # First macOS Network Extension/VPN consent remains a human onboarding step.
  bash "$DOTFILES_DIR/install_tailscale.sh" || exit 1
  # Server availability is specific to Carter; never apply it to a laptop.
  if [[ "$(/usr/sbin/scutil --get LocalHostName 2>/dev/null | tr '[:upper:]' '[:lower:]')" == carter ]]; then
    python3 "$DOTFILES_DIR/src/carter/always_on.py" --lock-on-login || exit 1
  fi
fi

# Clone the GitHub repos this machine expects into ~/src/github. Skips repos
# already on disk and repos the current git auth can't reach; never fatal.
if [[ "$CARTER_SERVER" == 0 ]]; then
  bash "$DOTFILES_DIR/install_repos.sh"
else
  log "Carter server: existing repositories retained; clone extra projects on demand"
fi

if [[ "$(uname)" == "Darwin" ]]; then
  /bin/sh "$DOTFILES_DIR/src/codex/workspace.sh" || exit 1
fi

# Move Spotlight off Command–Space before starting Ghostty.
if [[ "$CARTER_SERVER" == 0 ]]; then
  bash "$DOTFILES_DIR/install_macos_defaults.sh" || exit 1
fi

if [[ "$(uname)" == "Darwin" && "$CARTER_SERVER" == 0 ]]; then
  case "${DOTFILES_GHOSTTY_PERMISSIONS:-auto}" in
    auto) if [[ -t 0 ]]; then ghostty_permissions=1; else ghostty_permissions=0; fi ;;
    *) ghostty_permissions="$DOTFILES_GHOSTTY_PERMISSIONS" ;;
  esac
  DOTFILES_GHOSTTY_PERMISSIONS="$ghostty_permissions" \
    /bin/sh "$DOTFILES_DIR/src/ghostty/install.sh" --quick-terminal || exit 1
fi

# Keep the familiar static wallpaper on workstations and Carter alike.
# No-ops on Linux and when every desktop already shows the asset.
bash "$DOTFILES_DIR/install_wallpaper.sh"

# macOS only: quiet the login banner, then install the user LaunchAgents kept
# in src/launchd/. See its README.md.
#   - com.taylor.mcp-tokens: bridge .env tokens into the launchd session at login
#     so GUI apps (Claude desktop, which don't read ~/.zshenv) inherit them.
#   - com.taylor.docker-prune: periodic safe Docker cleanup (no-ops when Docker
#     is down).
#   - com.taylor.storage-retention: 6-hourly cleanup of agent-work leftovers
#     (merged worktrees, untracked worktree installs, stale build jobs).
#   - com.taylor.claude-tmp-gc: daily 30-day cleanup of Claude Code scratchpads
#     (CLAUDE_CODE_TMPDIR moves them out of /tmp so reboots keep them).
#   - com.taylor.keyrepeat: re-apply the persisted key-repeat preference to the
#     live HID system at each login (the live store resets every boot).
# No-op on Linux/devcontainers.
if [[ "$(uname)" == "Darwin" && "$CARTER_SERVER" == 0 ]]; then
  # ~/.hushlogin suppresses Terminal's "Last login: ..." banner on every new
  # shell. Presence is the whole signal — the file's contents are irrelevant, so
  # creating it is idempotent and never clobbers anything.
  if [[ ! -f "$HOME/.hushlogin" ]]; then
    touch "$HOME/.hushlogin"
    log "🤫 Created ~/.hushlogin (silences the login banner)"
  fi

  UID_NUM=$(id -u)
  mkdir -p "$HOME/Library/LaunchAgents"
  for LA_LABEL in com.taylor.mcp-tokens com.taylor.docker-prune com.taylor.storage-retention com.taylor.keyrepeat com.taylor.claude-tmp-gc; do
    LA_SRC="$DOTFILES_DIR/src/launchd/$LA_LABEL.plist"
    LA_DEST="$HOME/Library/LaunchAgents/$LA_LABEL.plist"
    if [[ ! -f "$LA_SRC" ]]; then
      log "⚠️  Missing $LA_SRC — skipping $LA_LABEL"
      continue
    fi
    ln -sf "$LA_SRC" "$LA_DEST"
    launchctl bootout "gui/$UID_NUM/$LA_LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$UID_NUM" "$LA_DEST" 2>/dev/null || true
    launchctl kickstart -k "gui/$UID_NUM/$LA_LABEL" 2>/dev/null || true
    log "🔗 Linked + loaded $LA_LABEL LaunchAgent"
  done

  # Passive pressure recorder. Scoped installer leaves a running capture intact.
  bash "$DOTFILES_DIR/src/agent-resource-monitor/install.sh"

  # com.taylor.zdr-harness: the Kickoff ZDR OpenCode harness. Only on machines
  # that have been set up for it (apps/zdr-agent/README.md); without its
  # secrets file the service would just fail its preflight every minute.
  if [[ -f "$HOME/.zdr-harness/.env" ]]; then
    LA_LABEL=com.taylor.zdr-harness
    LA_DEST="$HOME/Library/LaunchAgents/$LA_LABEL.plist"
    ln -sf "$DOTFILES_DIR/apps/zdr-agent/launchd/$LA_LABEL.plist" "$LA_DEST"
    launchctl bootout "gui/$UID_NUM/$LA_LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$UID_NUM" "$LA_DEST" 2>/dev/null || true
    log "🔗 Linked + loaded $LA_LABEL LaunchAgent"
    # The macOS app needs Xcode, so it is not built here: run `zdr-harness app`.
  fi

  # com.taylor.smart-record: the screen-recording engine agents drive through
  # the smart-record MCP. Built with swiftc (Command Line Tools are enough);
  # skipped when no Swift toolchain is installed. See mcps/smart-record/README.md.
  if [[ -z "${DOTFILES_INSTALL_SMART_RECORD+x}" && -r "$DOTFILES_DIR/.env" ]]; then
    . "$DOTFILES_DIR/src/lib/read-env.sh"
    smart_record_setting="$(ENV_FILE="$DOTFILES_DIR/.env" env_export DOTFILES_INSTALL_SMART_RECORD 2>/dev/null)" && eval "$smart_record_setting"
  fi
  if [[ "${DOTFILES_INSTALL_SMART_RECORD:-1}" == 0 ]]; then
    log "Smart Record skipped (DOTFILES_INSTALL_SMART_RECORD=0)"
  elif xcrun --find swiftc >/dev/null 2>&1; then
    if bash "$DOTFILES_DIR/mcps/smart-record/src/install.sh" >/dev/null; then
      log "🎥 Built + loaded com.taylor.smart-record LaunchAgent"
    else
      log "⚠️  smart-record install failed — run mcps/smart-record/src/install.sh to see why"
    fi
  fi
fi

if [[ "$CARTER_SERVER" == 1 ]]; then
  python3 "$DOTFILES_DIR/src/carter/server_mode.py" apply || exit 1
  if [[ -f "$HOME/.local/state/carter-plex/configured.json" ]]; then
    python3 "$DOTFILES_DIR/src/carter/plex.py" setup || exit 1
  fi
  log "Carter server role applied; Device Management installs/reviews the generated notification profile"
fi

# Capture start time from devcontainer onCreateCommand and calculate total setup time
START_TIMESTAMP_FILE="/tmp/dotfiles-setup-start.timestamp"
if [[ -f "$START_TIMESTAMP_FILE" ]]; then
  SETUP_START=$(cat "$START_TIMESTAMP_FILE")
  # %3N is a GNU date extension; BSD/macOS date leaves it literal, so fall back
  # to whole seconds rather than feeding "…%3N" into the arithmetic below.
  SETUP_END=$(date +%s.%3N)
  [[ "$SETUP_END" == *N* ]] && SETUP_END=$(date +%s)
  TOTAL_DURATION=$(awk "BEGIN {printf \"%.2f\", $SETUP_END - $SETUP_START}" 2>/dev/null)
  log "📊 TOTAL SETUP TIME: ${TOTAL_DURATION}s"
  rm -f "$START_TIMESTAMP_FILE" 2>/dev/null
fi

log "✅ Setup complete"
