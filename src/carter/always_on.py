#!/usr/bin/env python3
"""Carter-only availability profile. Never handles login passwords or FileVault.

Default applies the user services and asks sudo for the power profile. --user-only
needs no administrator authentication. --lock-on-login explicitly opts in to a
once-per-login desktop lock; it does not lock the current desktop during setup.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import socket
import subprocess
import sys
import time
from carter import configure_standard_screen_sharing, standard_screen_sharing_enabled

ROOT = Path(__file__).resolve().parent
POWER = {'sleep': 0, 'displaysleep': 0, 'disksleep': 0, 'powernap': 0,
         'womp': 1, 'tcpkeepalive': 1, 'autorestart': 1}
CAFFEINATE = 'com.taylor.caffeinate'
LOCK = 'com.taylor.carter-lock-on-login'


def run(args, check=True):
    return subprocess.run([str(a) for a in args], text=True, capture_output=True, check=check)


def require_carter():
    names = {socket.gethostname().split('.')[0].lower()}
    for key in ('LocalHostName', 'HostName'):
        names.add(run(['/usr/sbin/scutil', '--get', key], False).stdout.strip().split('.')[0].lower())
    if platform.system() != 'Darwin' or 'carter' not in names or os.geteuid() == 0:
        raise RuntimeError('Run on Carter as its logged-in user, without sudo.')


def install_plist(path, contents):
    data = plistlib.dumps(contents)
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        backup = path.with_name(path.name + f'.before-carter-{time.time_ns()}')
        shutil.copy2(path, backup, follow_symlinks=True)
        path.unlink()  # Previous content is preserved above, including symlink target.
    path.write_bytes(data)
    path.chmod(0o600)
    return True


def user_setup(lock_on_login=False):
    home = Path.home()
    agents = home / 'Library/LaunchAgents'
    for flags in (['-currentHost'], []):
        run(['/usr/bin/defaults', *flags, 'write', 'com.apple.screensaver', 'idleTime', '-int', '0'])
    dest = agents / f'{CAFFEINATE}.plist'
    changed = install_plist(dest, {'Label': CAFFEINATE,
        'ProgramArguments': ['/usr/bin/caffeinate', '-dims'], 'RunAtLoad': True, 'KeepAlive': True})
    domain = f'gui/{os.getuid()}'
    loaded = run(['/bin/launchctl', 'print', f'{domain}/{CAFFEINATE}'], False).returncode == 0
    if changed and loaded:
        run(['/bin/launchctl', 'bootout', f'{domain}/{CAFFEINATE}'])
        loaded = False
    if not loaded:
        run(['/bin/launchctl', 'enable', f'{domain}/{CAFFEINATE}'])
        run(['/bin/launchctl', 'bootstrap', domain, dest])
    if lock_on_login or (agents / f'{LOCK}.plist').exists():
        build = home / 'Library/Application Support/carter'
        build.mkdir(parents=True, exist_ok=True)
        source = ROOT / 'lock-screen.swift'
        binary = build / 'lock-screen'
        saved_source = build / 'lock-screen.swift'
        if not binary.exists() or not saved_source.exists() or source.read_bytes() != saved_source.read_bytes():
            run(['/usr/bin/xcrun', 'swiftc', '-O', source, '-o', binary])
            shutil.copy2(source, saved_source)
        run([binary, '--check'])
        # Applied by macOS at the next Aqua login. Do not bootstrap and lock the
        # user's live work while provisioning. Retries only if lock fails.
        install_plist(agents / f'{LOCK}.plist', {'Label': LOCK,
            'ProgramArguments': [str(binary)], 'RunAtLoad': True,
            'LimitLoadToSessionType': 'Aqua', 'KeepAlive': {'SuccessfulExit': False},
            'ThrottleInterval': 15})
        print('Desktop lock installed for next login; current session left open.')


def power_setup():
    current = power_settings()
    if any(current.get(key) != value for key, value in POWER.items()):
        args = [value for pair in POWER.items() for value in pair]
        subprocess.run(['sudo', '/usr/bin/pmset', '-c', *map(str, args)], check=True)
    # A nonzero delay logs the account out and kills its user services.
    delay = run(['/usr/bin/defaults', 'read', '/Library/Preferences/.GlobalPreferences',
                 'com.apple.autologout.AutoLogOutDelay'], False).stdout.strip()
    if delay not in ('', '0'):
        subprocess.run(['sudo', '/usr/bin/defaults', 'write', '/Library/Preferences/.GlobalPreferences',
                        'com.apple.autologout.AutoLogOutDelay', '-int', '0'], check=True)
    configure_standard_screen_sharing()
    # Do not overwrite wake schedules, disable security updates, or use the
    # newer autorestartatconnect feature unsupported by the M1 Mac mini.


def power_settings():
    values = {}
    for line in run(['/usr/bin/pmset', '-g', 'custom']).stdout.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[0] in POWER:
            values[fields[0]] = int(fields[1])
    return values


def report():
    agents = Path.home() / 'Library/LaunchAgents'
    power = power_settings()
    auto = run(['/usr/bin/defaults', 'read', '/Library/Preferences/com.apple.loginwindow', 'autoLoginUser'], False)
    fv = run(['/usr/bin/fdesetup', 'status'], False).stdout.strip()
    caffeinate = run(['/bin/launchctl', 'print', f'gui/{os.getuid()}/{CAFFEINATE}'], False)
    # Never print launchctl's full environment or account preference dumps.
    running = any(line.strip() == 'state = running' for line in caffeinate.stdout.splitlines())
    result = {'power': power, 'power_ready': all(power.get(k) == v for k, v in POWER.items()),
              'caffeinate_running': running, 'filevault': fv,
              'automatic_login_user': auto.stdout.strip() or None,
              'standard_screen_sharing': standard_screen_sharing_enabled(),
              'lock_on_next_login_installed': (agents / f'{LOCK}.plist').is_file()}
    result['unattended_login_configured'] = (fv == 'FileVault is Off.' and
        result['automatic_login_user'] == 'taylor' and result['lock_on_next_login_installed'])
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--user-only', action='store_true')
    parser.add_argument('--lock-on-login', action='store_true')
    args = parser.parse_args()
    require_carter()
    if not args.check:
        user_setup(args.lock_on_login)
        if not args.user_only:
            power_setup()
    state = report()
    if args.check and not (state['power_ready'] and state['caffeinate_running'] and
                           state['unattended_login_configured'] and state['standard_screen_sharing']):
        return 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f'Carter always-on setup: {exc}', file=sys.stderr)
        sys.exit(2)
