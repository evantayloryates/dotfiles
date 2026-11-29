#!/bin/zsh

# Setup provisions the environment. Shell startup only activates it.
DOTFILES_PY_VENV_DIR="${DOTFILES_PY_VENV_DIR:-$HOME/.venvs/dotfiles}"
if [[ "$VIRTUAL_ENV" != "$DOTFILES_PY_VENV_DIR" &&
      -x "$DOTFILES_PY_VENV_DIR/bin/python" && -f "$DOTFILES_PY_VENV_DIR/bin/activate" ]]; then
  source "$DOTFILES_PY_VENV_DIR/bin/activate"
fi
