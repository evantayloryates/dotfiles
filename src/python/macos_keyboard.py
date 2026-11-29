#!/usr/bin/env python3
"""Remove the retired native Caps Lock → Control mapping from macOS."""

import plistlib
import subprocess
import sys

CAPS_LOCK = 0x700000039
RIGHT_CONTROL = 0x7000000E4
SOURCE = "HIDKeyboardModifierMappingSrc"
DESTINATION = "HIDKeyboardModifierMappingDst"
MAPPING_PREFIX = "com.apple.keyboard.modifiermapping."
ACTIVATE_SETTINGS = (
    "/System/Library/PrivateFrameworks/SystemAdministration.framework/Resources/"
    "activateSettings"
)
DEFAULTS = ("/usr/bin/defaults", "-currentHost")


def run(*args):
    return subprocess.check_output(args)


def modifier_preferences():
    prefs = plistlib.loads(run(*DEFAULTS, "export", "NSGlobalDomain", "-"))
    return {key: pairs for key, pairs in prefs.items() if key.startswith(MAPPING_PREFIX)}


def legacy_caps_control(pair):
    # A source of zero is the legacy native representation for Caps Lock.
    return pair.get(SOURCE) in (CAPS_LOCK, 0) and pair.get(DESTINATION) == RIGHT_CONTROL


def dictionary_xml(pair):
    xml = plistlib.dumps(pair).decode()
    return xml[xml.index("<dict>"):xml.rindex("</dict>") + len("</dict>")]


def main():
    if sys.platform != "darwin":
        return
    preferences = modifier_preferences()
    updates = {}
    for key, pairs in preferences.items():
        wanted = [pair for pair in pairs if not legacy_caps_control(pair)]
        if wanted != pairs:
            updates[key] = wanted
    if not updates:
        print("No legacy macOS Caps Lock mapping to remove")
        return

    for key, pairs in updates.items():
        if pairs:
            run(*DEFAULTS, "write", "-g", key, "-array", *(dictionary_xml(pair) for pair in pairs))
        else:
            run(*DEFAULTS, "delete", "-g", key)
    saved = modifier_preferences()
    if any(saved.get(key, []) != pairs for key, pairs in updates.items()):
        raise RuntimeError("Could not verify removal of the legacy Caps Lock mapping")
    run(ACTIVATE_SETTINGS, "-u")
    print(f"Removed legacy macOS Caps Lock mapping from {len(updates)} keyboard(s)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Keyboard cleanup failed: {error}", file=sys.stderr)
        sys.exit(1)
