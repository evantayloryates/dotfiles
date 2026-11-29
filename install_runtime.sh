#!/usr/bin/env bash
# Provision Python and the locked JavaScript parser dependencies for cs and previews.
set -euo pipefail

root="$(cd "$(dirname "$0")" && pwd -P)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
venv="${DOTFILES_PY_VENV_DIR:-$HOME/.venvs/dotfiles}"
python="$venv/bin/python"

if ! "$python" -c 'import tomllib' >/dev/null 2>&1; then
  if ! command -v python3.13 >/dev/null; then
    echo 'Python 3.13 is required to build the dotfiles environment. Run install_brew.sh first.' >&2
    exit 1
  fi
  if [[ -e "$venv" || -L "$venv" ]]; then
    if [[ -L "$venv" || ! -f "$venv/pyvenv.cfg" ]]; then
      if [[ -L "$venv" ]] || ! rmdir "$venv"; then
        echo "Existing Python environment needs manual review: $venv" >&2
        exit 1
      fi
    else
      backup="$(mktemp -d "$venv.backup.XXXXXX")"
      mv "$venv" "$backup/venv"
      echo "Previous dotfiles Python environment saved under $backup"
    fi
  fi
  python3.13 -m venv "$venv"
  echo "Created dotfiles Python environment at $venv"
fi

if ! "$python" -c 'from PIL import Image, ImageDraw, ImageFont' >/dev/null 2>&1; then
  "$python" -m pip --version >/dev/null 2>&1 || "$python" -m ensurepip
  "$python" -m pip install --disable-pip-version-check Pillow==12.3.0
fi
"$python" -c 'from PIL import Image, ImageDraw, ImageFont; import tomllib'

js="$root/src/javascript"
stamp="$js/node_modules/.dotfiles-lock.sha256"
lock_hash="$(shasum -a 256 < "$js/package-lock.json")"
if [[ ! -f "$stamp" || "$(cat "$stamp")" != "$lock_hash" ]] ||
   ! npm ls --prefix "$js" --all --omit=dev >/dev/null 2>&1; then
  npm ci --prefix "$js" --ignore-scripts --no-audit --no-fund
  printf '%s\n' "$lock_hash" > "$stamp"
fi
echo 'Dotfiles Python and JavaScript runtime ready'
