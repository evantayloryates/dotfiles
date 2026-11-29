#!/bin/sh
# Configure the actual checkout, global MCP registrations, and first desktop open.
set -eu
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/../.." && pwd)
. "$root/src/carter/role.sh"
if dotfiles_is_carter; then
    export DOTFILES_INSTALL_SMART_RECORD=0
fi
if [ "$(git -C "$root" rev-parse --show-toplevel 2>/dev/null)" != "$root" ] ||
   ! [ "$HOME/dotfiles" -ef "$root" ]; then
    echo 'Clone dotfiles and link ~/dotfiles to this checkout before configuring Codex.' >&2
    exit 1
fi
cli="$HOME/.local/bin/codex"
python="${DOTFILES_PY_VENV_DIR:-$HOME/.venvs/dotfiles}/bin/python"
if ! [ -x "$cli" ] || ! [ -x "$python" ]; then
    echo 'Install the Codex CLI and dotfiles Python runtime before configuring this workspace.' >&2
    exit 1
fi

if [ -z "${DOTFILES_INSTALL_SMART_RECORD+x}" ] && [ -r "$root/.env" ]; then
    . "$root/src/lib/read-env.sh"
    if setting=$(ENV_FILE="$root/.env" PATH="${python%/*}:$PATH" env_export DOTFILES_INSTALL_SMART_RECORD 2>/dev/null); then
        eval "$setting"
        export DOTFILES_INSTALL_SMART_RECORD
    fi
fi
/bin/bash "$root/install_runtime.sh" --codex-mcps
"$python" -B "$root/src/mcps/install-client-registrations.py" --codex-workspace --apply --verify-cli "$cli"

codex_home="${CODEX_HOME:-$HOME/.codex}"
if dotfiles_is_carter; then
    echo 'Carter server: Codex CLI/MCP setup ready; desktop opens on demand'
    exit 0
fi
opened="$codex_home/.dotfiles-workspace-opened"
if [ -f "$opened" ] && [ "$(cat "$opened")" = "$root" ]; then
    echo 'Codex desktop workspace already opened by setup'
else
    "$cli" app "$root"
    (umask 077; printf '%s\n' "$root" > "$opened")
fi
