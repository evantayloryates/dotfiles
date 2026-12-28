#!/bin/sh
# Run on Piper locally or via bin/piper ssh sh -s < src/piper/baseline.sh.
# No sudo, no secret-bearing command lines, no application logs or user data.
set -u
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
if [ "$(scutil --get LocalHostName)" != piper ]; then
  echo 'Expected LocalHostName piper. Verify the target first.' >&2
  exit 1
fi
date -u; sw_vers; sysctl -n hw.model machdep.cpu.brand_string hw.memsize
uptime; id -un; stat -f 'console user: %Su' /dev/console
fdesetup status
nvram BootPreference 2>/dev/null || echo 'BootPreference absent or unreadable'
pmset -g custom
pmset -g batt
system_profiler SPPowerDataType | grep -E 'Cycle Count|Maximum Capacity|Condition:|Wattage|Connected:|Charging:'
df -h /System/Volumes/Data
/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate
route -n get default 2>/dev/null | grep interface
for port in 22 5900; do nc -G 3 -vz 127.0.0.1 "$port" 2>&1; done
test ! -r /etc/ssh/ssh_host_ed25519_key.pub || ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
for job in system/com.openssh.sshd system/com.apple.screensharing; do
  echo "$job"
  launchctl print "$job" 2>/dev/null | grep -E '^[[:space:]]*(state|runs|last exit code) =' | head -3
done
echo 'Relevant launch jobs (labels and restart flags only)'
for job in /Library/LaunchDaemons/*.plist /Library/LaunchAgents/*.plist "$HOME"/Library/LaunchAgents/*.plist; do
  [ -f "$job" ] || continue
  case "$(basename "$job" | tr '[:upper:]' '[:lower:]')" in
    *piper*|*tailscale*|*kickoff*|*bug*|*claude*|*codex*|*docker*|*pf.*|*firewall*)
      echo "$(basename "$job")"
      for key in Label RunAtLoad KeepAlive StartInterval; do
        value=$(plutil -extract "$key" raw -o - "$job" 2>/dev/null) || continue
        printf '  %s %s\n' "$key" "$value"
      done ;;
  esac
done
echo 'Process owners and executable names only'
ps -A -o user=,comm= | awk '{user=$1; $1=""; sub(/^.*\//,""); print user, $0}' | grep -Ei 'tailscale|ipnExtension|screensharing|sshd|docker|claude|codex|bugsby|caffeinate|kickoff-bot' | sort -u | head -40
exit 0
