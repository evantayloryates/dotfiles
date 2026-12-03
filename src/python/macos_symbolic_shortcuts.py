#!/usr/bin/env python3
"""Set Spotlight and screenshot shortcuts for the current macOS user."""

import argparse
import plistlib
import subprocess

from macos_keyboard import ACTIVATE_SETTINGS

DEFAULTS = "/usr/bin/defaults"
DOMAIN = "com.apple.symbolichotkeys"
KEY = "AppleSymbolicHotKeys"
SHIFT_COMMAND = (1 << 17) | (1 << 20)
CONTROL = 1 << 18
OPTION = 1 << 19

# macOS symbolic shortcut IDs for screen/selection, file/clipboard, and Spotlight.
SHORTCUTS = {
    "28": (ord("3"), 20, SHIFT_COMMAND | CONTROL),  # full screen to file
    "29": (ord("3"), 20, SHIFT_COMMAND),            # full screen to clipboard
    "30": (ord("4"), 21, SHIFT_COMMAND | CONTROL),  # selection to file
    "31": (ord("4"), 21, SHIFT_COMMAND),            # selection to clipboard
    "64": (ord(" "), 49, OPTION),                   # Show Spotlight search
}


def current_shortcuts():
    preferences = subprocess.check_output([DEFAULTS, "export", DOMAIN, "-"])
    return plistlib.loads(preferences).get(KEY, {})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repair", action="store_true",
        help="reload macOS shortcuts even when the saved values already match",
    )
    args = parser.parse_args()
    current = current_shortcuts()
    wanted = {}
    updates = []
    for shortcut_id, parameters in SHORTCUTS.items():
        previous = current.get(shortcut_id, {})
        if shortcut_id != "64" and "value" in previous:
            stored = previous["value"].get("parameters", [])
            if len(stored) < 2 or stored[1] != parameters[1]:
                raise SystemExit(f"Screenshot shortcut {shortcut_id} uses an unexpected key; review it in System Settings.")
        entry = {"enabled": True, "value": {"parameters": list(parameters), "type": "standard"}}
        wanted[shortcut_id] = entry
        if previous != entry:
            xml = plistlib.dumps(entry).decode()
            updates.extend((shortcut_id, xml[xml.index("<dict>"):xml.rindex("</dict>") + len("</dict>")]))
    if not updates:
        if args.repair:
            subprocess.run([ACTIVATE_SETTINGS, "-u"], check=True)
            if any(current_shortcuts().get(shortcut_id) != entry for shortcut_id, entry in wanted.items()):
                raise SystemExit("Shortcuts changed while reloading; run setup again")
            print("Spotlight and screenshot shortcuts reloaded from verified preferences")
            return
        print("Spotlight and screenshot shortcuts already configured")
        return
    subprocess.run([DEFAULTS, "write", DOMAIN, KEY, "-dict-add", *updates], check=True)
    saved = current_shortcuts()
    if any(saved.get(shortcut_id) != entry for shortcut_id, entry in wanted.items()):
        raise SystemExit("Could not verify the saved Spotlight and screenshot shortcuts")
    subprocess.run([ACTIVATE_SETTINGS, "-u"], check=True)
    print("Spotlight and screenshot shortcuts configured")


if __name__ == "__main__":
    main()
