#!/usr/bin/env bash
#
# Global git settings this machine expects. Idempotent: a key is written only
# when its value differs, and nothing else in ~/.gitconfig is touched.
#
# git log: `git log` in a terminal is drawn by
# src/functions/git/git_log_pretty.py, which needs no git config of its own
# (rows come from an explicit --format) and pages through git's pager, `git var
# GIT_PAGER` (less, LESS=FRX). The settings below keep native git log, which
# pipes, scripts and `command git log` still get, on git's defaults:
#   format.pretty, log.date   unset: native git log keeps its medium format
#   pager.log                 unset: native git log still pages
# GIT_PAGER must not be exported by the shell (src/exports) or nothing pages.

log() {
  local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
  echo "$msg"
  echo "$msg" >> "$HOME/log.txt"
}

if ! command -v git >/dev/null 2>&1; then
  log "⚠️  git not found — skipping git config"
  exit 0
fi

SETTINGS=(
  "user.name=Evan Taylor Yates"
  "user.email=evantayloryates@gmail.com"
  "pager.branch=false"   # `git branch` prints straight to the terminal, unpaged
)
for kv in "${SETTINGS[@]}"; do
  key="${kv%%=*}" value="${kv#*=}"
  if [[ "$(git config --global --get "$key")" != "$value" ]]; then
    git config --global "$key" "$value" || exit 1
    log "🔧 git config --global $key $value"
  fi
done

if [[ "$(uname)" == "Darwin" ]]; then
  . "$(cd "$(dirname "$0")" && pwd -P)/src/lib/resolve-binary.sh"
  if ! GH="$(resolve_binary gh)"; then
    log "❌ GitHub CLI is required for macOS setup. Run install_brew.sh to install it."
    exit 1
  fi
  if ! "$GH" auth status --hostname github.com >/dev/null 2>&1; then
    if [[ ! -t 0 ]]; then
      log "❌ GitHub sign-in is required. Run 'gh auth login --hostname github.com --web --git-protocol https' in Terminal and rerun setup."
      exit 1
    fi
    "$GH" auth login --hostname github.com --web --git-protocol https || exit 1
  fi
  login="$("$GH" api --hostname github.com user --jq .login)" || exit 1
  if [[ "$login" != evantayloryates ]]; then
    log "❌ GitHub CLI must have evantayloryates as the active account. Switch accounts and rerun setup."
    exit 1
  fi
  helper="$(git config --global --get-all credential.https://github.com.helper | tail -n 1)"
  if [[ "$helper" != "!$GH auth git-credential" ]]; then
    "$GH" auth setup-git --hostname github.com || exit 1
  fi
  log "GitHub CLI authenticated as $login; HTTPS Git credentials configured"
fi

for key in format.pretty log.date pager.log; do
  if git config --global --get "$key" >/dev/null; then
    log "⚠️  git config --global $key is set; native git log will differ from git's default (see install_git.sh)"
  fi
done
