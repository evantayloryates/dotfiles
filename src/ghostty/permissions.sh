#!/bin/sh
# Run in a dedicated Ghostty window so the Apple Events request belongs to it.
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/../.." && pwd) || exit 1
while :; do
    "$root/bin/notif" permissions
    result=$?
    case "$result" in
        0) exit 0 ;;
        77) /usr/bin/open 'x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility' ;;
        78) /usr/bin/open 'x-apple.systempreferences:com.apple.preference.security?Privacy_Automation' ;;
    esac
    printf '\nPress Return to recheck Ghostty permissions, or close this window. '
    IFS= read -r response || exit "$result"
done
