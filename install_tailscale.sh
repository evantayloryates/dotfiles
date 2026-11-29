#!/bin/bash
# The shared broker is installed by install.sh before this stage.
set -euo pipefail
[[ "$(uname)" == Darwin ]] || exit 0
root="$(cd "$(dirname "$0")" && pwd -P)"
exec python3 "$root/src/tailscale/setup.py" "$@"
