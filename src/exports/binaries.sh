#!/bin/zsh
# Explicit interpreter overrides consumed by src/lib/resolve-binary.sh.
#
# A <NAME>_PATH set here is TRUSTED BY CONTRACT — resolve_binary returns it
# without checking that it exists or is executable. Set one only when you want
# to pin an exact binary; leave it unset to let the resolver probe
# BINARY_SEARCH_DIRS instead.
#
# Keep the existing /usr/local installation on machines that have it.
# Other machines resolve npx through the normal search, including Homebrew.
if [[ -z "${NPX_PATH:-}" && -x /usr/local/bin/npx ]]; then
    export NPX_PATH=/usr/local/bin/npx
fi
