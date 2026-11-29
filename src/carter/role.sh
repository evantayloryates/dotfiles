#!/bin/sh
# Machine identity, never a caller-supplied role override.
dotfiles_is_carter() {
    [ "$(uname)" = Darwin ] &&
        [ "$(/usr/sbin/scutil --get LocalHostName 2>/dev/null | tr '[:upper:]' '[:lower:]')" = carter ]
}
