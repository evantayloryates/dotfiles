#!/bin/sh
# Make ~/.local/bin/codex the single codex entry point, linked to this repo's
# launcher. --setup also checks authentication and desktop Computer Use.
set -eu
case "${1:-}" in
    ''|--setup) ;;
    *) echo 'Usage: install.sh [--setup]' >&2; exit 2 ;;
esac
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
cli="$HOME/.local/bin/codex"
version=$("$here/codex" --version)
if [ -L "$cli" ] || [ -e "$cli" ]; then
    if ! { [ -L "$cli" ] && [ "$cli" -ef "$here/codex" ]; }; then
        echo "Move the existing $cli before installing the desktop Codex launcher." >&2
        exit 1
    fi
else
    mkdir -p "$HOME/.local/bin"
    ln -s "$here/codex" "$cli"
fi
echo "Codex CLI ready at $cli ($version)"

[ "${1:-}" = --setup ] || exit 0
if ! "$cli" login status >/dev/null 2>&1; then
    if [ ! -t 0 ]; then
        echo "Sign in with '$cli login' in Terminal, then rerun setup." >&2
        exit 1
    fi
    "$cli" login
    "$cli" login status >/dev/null
fi
echo 'Codex CLI authentication verified'

if [ -d "${CODEX_HOME:-$HOME/.codex}/computer-use/Codex Computer Use.app" ] &&
   plugins=$("$cli" plugin list --marketplace openai-bundled --json) &&
   printf '%s\n' "$plugins" | /usr/bin/python3 -c '
import json, sys

desktop_plugins = {"computer-use@openai-bundled", "unified-computer-use@openai-bundled"}
plugins = json.load(sys.stdin)["installed"]
sys.exit(0 if any(p.get("pluginId") in desktop_plugins and p.get("enabled") is True for p in plugins) else 1)
'; then
    echo 'Codex Computer Use plugin enabled and macOS helper installed'
else
    echo 'Enable Computer Use for Any App in the desktop app and complete its macOS prompts, then rerun setup.' >&2
    exit 1
fi
