#!/bin/sh
# Run locally on Piper as an administrator during provisioning.
set -eu
[ "$(scutil --get LocalHostName | tr '[:upper:]' '[:lower:]')" = piper ] || {
  echo "Run this only on Piper." >&2
  exit 1
}
server=/Library/Preferences/com.apple.ScreenSharingServer
management=/Library/Preferences/com.apple.RemoteManagement
sudo /usr/bin/defaults write "$server" hostSettings -dict-add preventHighPerformanceConnections -bool true
sudo /usr/bin/defaults write "$management" RestoreMachineState -bool false
/usr/bin/defaults export "$server" - | /usr/bin/plutil -extract hostSettings.preventHighPerformanceConnections raw - | grep -qx true
[ "$(/usr/bin/defaults read "$management" RestoreMachineState)" = 0 ]
echo "Preferences verified. Test a fresh piper vnc connection from Penelope."
