#!/bin/sh
set -eu

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
target="$HOME/.config/karabiner"
linked=0

test -f "$source_dir/karabiner.json"
if [ -L "$target" ]; then
  [ "$target" -ef "$source_dir" ] || {
    echo "Existing Karabiner symlink points elsewhere: $target" >&2
    exit 1
  }
elif [ -e "$target" ]; then
  echo "Existing Karabiner directory must be migrated before install: $target" >&2
  exit 1
else
  mkdir -p "$HOME/.config"
  ln -s "$source_dir" "$target"
  linked=1
fi

if [ "$linked" -eq 1 ] && command -v launchctl >/dev/null 2>&1; then
  domain="gui/$(id -u)"
  for label in org.pqrs.service.agent.Karabiner-Console-User-Server-v3 \
               org.pqrs.service.agent.Karabiner-Console-User-Server; do
    if launchctl print "$domain/$label" >/dev/null 2>&1; then
      if ! launchctl kickstart -k "$domain/$label"; then
        echo "Karabiner could not restart its user server; it can reload the link at the next login." >&2
      fi
      break
    fi
  done
fi
echo "Karabiner source linked: $target -> $source_dir"
