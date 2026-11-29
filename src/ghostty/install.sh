#!/bin/sh
set -eu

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
