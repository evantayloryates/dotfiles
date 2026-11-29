#!/usr/bin/env python3
"""Assign Option–Space to Spotlight in the current macOS user session."""

import plistlib
import subprocess

from macos_keyboard import ACTIVATE_SETTINGS

DEFAULTS = "/usr/bin/defaults"
DOMAIN = "com.apple.symbolichotkeys"
KEY = "AppleSymbolicHotKeys"
SPOTLIGHT_SEARCH = "64"
OPTION_SPACE = {
    "enabled": True,
    "value": {"parameters": [32, 49, 1 << 19], "type": "standard"},
}


def current_shortcuts():
    preferences = subprocess.check_output([DEFAULTS, "export", DOMAIN, "-"])
    return plistlib.loads(preferences).get(KEY, {})


def main():
    if current_shortcuts().get(SPOTLIGHT_SEARCH) == OPTION_SPACE:
        print("Spotlight already uses Option–Space")
        return
    xml = plistlib.dumps(OPTION_SPACE).decode()
    entry = xml[xml.index("<dict>"):xml.rindex("</dict>") + len("</dict>")]
    subprocess.run(
        [DEFAULTS, "write", DOMAIN, KEY, "-dict-add", SPOTLIGHT_SEARCH,
         entry],
        check=True,
    )
    if current_shortcuts().get(SPOTLIGHT_SEARCH) != OPTION_SPACE:
        raise SystemExit("Could not verify the saved Spotlight shortcut")
    subprocess.run([ACTIVATE_SETTINGS, "-u"], check=True)
    print("Spotlight set to Option–Space")


if __name__ == "__main__":
    main()
