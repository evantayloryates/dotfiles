#!/bin/sh
set -eu

mode="${1:-}"
if [ "$#" -gt 1 ] || { [ -n "$mode" ] && [ "$mode" != --permissions ] && [ "$mode" != --quick-terminal ]; }; then
  echo 'Usage: install.sh [--permissions|--quick-terminal]' >&2
  exit 2
fi

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
config_home=${XDG_CONFIG_HOME:-$HOME/.config}
case "$config_home" in
  /*) ;;
  *) config_home="$HOME/.config" ;;
esac
target="$config_home/ghostty"

test -f "$source_dir/config"
if [ -L "$target" ]; then
  [ "$target" -ef "$source_dir" ] || {
    echo "Existing Ghostty symlink points elsewhere: $target" >&2
    exit 1
  }
elif [ -e "$target" ]; then
  echo "Existing Ghostty directory must be migrated before install: $target" >&2
  exit 1
else
  mkdir -p "$config_home"
  ln -s "$source_dir" "$target"
fi

mac_config="$HOME/Library/Application Support/com.mitchellh.ghostty"
for local_config in "$mac_config/config.ghostty" "$mac_config/config"; do
  if [ -s "$local_config" ] && ! [ "$local_config" -ef "$target/config" ]; then
    echo "Ghostty loads $local_config after $target/config; local settings can override the dotfiles config." >&2
  fi
done
echo "Ghostty source linked: $target -> $source_dir"

if [ "$(/usr/bin/uname -s)" = Darwin ]; then
  echo 'Enable Ghostty under Privacy & Security → Device Control and Data Access (Accessibility on earlier macOS). For notif clear, also approve System Events if macOS prompts.'
  check_permissions=0
  if [ "$mode" = --permissions ] || [ "${DOTFILES_GHOSTTY_PERMISSIONS:-0}" = 1 ]; then
    check_permissions=1
  fi
  if [ "$mode" = --quick-terminal ] || [ "$check_permissions" -eq 1 ]; then
    app=/Applications/Ghostty.app
    [ -d "$app" ] || app="$HOME/Applications/Ghostty.app"
    if [ ! -d "$app" ]; then
      echo 'Install Ghostty before setting up the quick terminal or permissions.' >&2
      exit 1
    fi
  fi
  if [ "$mode" = --quick-terminal ]; then
    "$app/Contents/MacOS/ghostty" +validate-config
    # Preserve live terminal sessions. Launch-only arguments are for a fresh
    # app instance; the repo config still supplies the global keybinding.
    if ! /usr/bin/pgrep -u "$(/usr/bin/id -u)" -x ghostty >/dev/null; then
      /usr/bin/open -g -a "$app" --args --initial-window=false
    fi
  fi
  if [ "$check_permissions" -eq 1 ]; then
    # Run the probe from Ghostty so macOS assigns the Apple Events request to
    # Ghostty rather than to whichever terminal invoked setup. Use an isolated
    # window to avoid loading global shortcuts a second time.
    /usr/bin/open -n -a "$app" --args --config-default-files=false \
      -e /bin/sh "$source_dir/permissions.sh"
    echo 'Ghostty permission check opened. Approve the System Events prompt if it appears.'
  fi
fi
