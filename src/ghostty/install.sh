#!/bin/sh
set -eu

if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != --permissions ]; }; then
  echo 'Usage: install.sh [--permissions]' >&2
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
  if [ "${1:-}" = --permissions ] || [ "${DOTFILES_GHOSTTY_PERMISSIONS:-0}" = 1 ]; then
    app=/Applications/Ghostty.app
    [ -d "$app" ] || app="$HOME/Applications/Ghostty.app"
    if [ ! -d "$app" ]; then
      echo 'Install Ghostty before opening its permission setup.' >&2
      exit 1
    fi
    # Run the probe from Ghostty so macOS assigns the Apple Events request to
    # Ghostty rather than to whichever terminal invoked setup. Use an isolated
    # window to avoid loading global shortcuts a second time.
    /usr/bin/open -n -a "$app" --args --config-default-files=false \
      -e /bin/sh "$source_dir/permissions.sh"
    echo 'Ghostty permission check opened. Approve the System Events prompt if it appears.'
  fi
fi
