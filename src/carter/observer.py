#!/usr/bin/env python3
"""Penelope's lightweight, failure-only Carter observer. No model polling.

Never runs on Carter, restarts a service, reads credentials, or opens a VNC
desktop. Local operational notifications are emitted only on stable transitions.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

import carter
from always_on import install_plist
from server_mode import private_json, read_json

STATE = Path.home() / '.local/state/carter-observer'
LABEL = 'com.taylor.carter-observer'
BAD = {'carter-unreachable', 'ssh-auth-failed', 'vnc-degraded', 'service-degraded', 'disk-low', 'startup-unlocked'}


def require_penelope():
    names = {name.split('.')[0] for name in carter.local_names()}
    if 'penelope' not in names or 'carter' in names or os.geteuid() == 0:
        raise RuntimeError('Install/run this observer on Penelope as its normal user, never on Carter.')


def own_tailnet_online():
    binary = Path('/Applications/Tailscale.app/Contents/MacOS/Tailscale')
    if not binary.is_file():
        return None
    try:
        result = subprocess.run([str(binary), 'status', '--json'], capture_output=True,
            text=True, env=dict(os.environ, TAILSCALE_BE_CLI='1'), timeout=5)
        data = json.loads(result.stdout)
        return data.get('BackendState') == 'Running' and bool(data.get('Self', {}).get('Online'))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def remote_health(config):
    argv = carter.ssh_args(config)
    argv[1:1] = ['-o', 'ConnectTimeout=3', '-o', 'ConnectionAttempts=1']
    command = ['python3', f'/Users/{config["user"]}/dotfiles/src/carter/server_mode.py', 'health']
    result = subprocess.run(argv + [shlex.join(command)], capture_output=True, text=True, timeout=12)
    if result.returncode:
        return None
    try:
        return json.loads(result.stdout)
    except ValueError:
        return None


def candidate(previous, config, now):
    ssh = carter.probe(config['host'], 22)['ready']
    vnc = carter.probe(config['host'], 5900)['ready']
    if not ssh or not vnc:
        if own_tailnet_online() is not True:
            return 'observer-offline', {}, False
        return ('carter-unreachable' if not ssh else 'vnc-degraded'), {}, False
    # Authentication is checked on every tick; deeper fields every 15 minutes.
    due = (now - previous.get('deep_checked_at', 0) >= 900 or previous.get('state') != 'healthy'
           or previous.get('candidate') != 'healthy' or now - previous.get('checked_at', 0) > 180)
    if due:
        health = remote_health(config)
        if health is None:
            return 'ssh-auth-failed', {}, True
        details = {'health': health, 'deep_checked_at': now}
    else:
        argv = carter.ssh_args(config)
        argv[1:1] = ['-o', 'ConnectTimeout=3', '-o', 'ConnectionAttempts=1']
        result = subprocess.run(argv + ['/usr/sbin/sysctl -n kern.boottime'], capture_output=True, text=True, timeout=8)
        if result.returncode:
            return 'ssh-auth-failed', {}, True
        health = previous.get('health', {})
        details = {}
        epoch = re.search(r'sec = (\d+)', result.stdout)
        if not epoch or int(epoch.group(1)) != health.get('boot_epoch'):
            health = remote_health(config)
            if health is None:
                return 'ssh-auth-failed', {}, True
            details = {'health': health, 'deep_checked_at': now}
    if health.get('maintenance'):
        return 'maintenance', details, True
    jobs = health.get('jobs', {})
    if any(jobs.get(label, {}).get('state') != 'running' for label in
           ('com.taylor.caffeinate', 'com.taylor.op-agent')):
        return 'service-degraded', details, True
    if health.get('free_bytes', 0) < 5 * 1024 ** 3:
        return 'disk-low', details, True
    return 'healthy', details, True


def advance(previous, observed, now):
    state = dict(previous)
    gap = bool(previous.get('checked_at') and now - previous['checked_at'] > 180)
    if gap:
        state['candidate_count'] = 0
        state['observation_gap'] = True
    count = state.get('candidate_count', 0) + 1 if state.get('candidate') == observed else 1
    if observed == 'observer-offline':
        count = 0  # Local disconnect cannot accumulate a Carter outage.
    state.update(checked_at=now, candidate=observed, candidate_count=count)
    old = state.get('state', 'unknown')
    threshold = 3 if observed in BAD else 2
    changed = observed != old and (count >= threshold or observed in ('maintenance', 'observer-offline'))
    if changed:
        state['state'] = observed
        events = state.get('events', [])
        state['events'] = (events + [{'at': now, 'from': old, 'to': observed}])[-50:]
    alert = changed and (observed in BAD or (observed == 'healthy' and old in BAD))
    return state, alert


def notification(state):
    helper = Path.home() / '.codex/skills/notify-macos/scripts/notify.py'
    if not helper.is_file():
        return {'accepted': False, 'reason': 'notification helper unavailable'}
    recovered = state == 'healthy'
    result = subprocess.run([sys.executable, str(helper), '--title',
        'Carter recovered' if recovered else 'Carter needs attention', '--message',
        'Remote server checks are healthy again.' if recovered else
        f'Server check: {state}. Run carter check for details.'], capture_output=True, text=True, timeout=25)
    return {'accepted': result.returncode == 0, 'destination': 'Penelope local notification'}


def tick(now=None):
    now = time.time() if now is None else now
    previous = read_json(STATE / 'state.json', {})
    config = carter.host_config()
    try:
        carter.guard(config)
        observed, details, authenticated = candidate(previous, config, now)
    except carter.Refused as exc:
        if not str(exc).startswith('Cannot resolve Carter address'):
            raise
        observed, details, authenticated = 'observer-offline', {}, False
    except (OSError, subprocess.TimeoutExpired, ValueError):
        observed, details, authenticated = 'observer-offline', {}, False
    health = details.get('health', previous.get('health', {}))
    boot_changed = health.get('boot_epoch') != previous.get('boot_epoch')
    first_seen = now if boot_changed else previous.get('boot_first_seen', now)
    boot_locked = (False if boot_changed else previous.get('boot_lock_verified', False)) or health.get('screen_state') == 'locked'
    # Only require lock once after a new boot. Never relock/alert on an ordinary
    # later manual maintenance unlock. Use observer time, not remote clock.
    if observed == 'healthy' and not boot_locked and now - first_seen > 180:
        observed = 'startup-unlocked'
    state, alert = advance(previous, observed, now)
    state.update(details, authenticated_ssh=authenticated,
                 boot_epoch=health.get('boot_epoch'), boot_first_seen=first_seen,
                 boot_lock_verified=boot_locked)
    if alert:
        state['last_notification'] = notification(observed)
    private_json(STATE / 'state.json', state)
    return {key: state.get(key) for key in ('state', 'candidate', 'candidate_count', 'checked_at', 'authenticated_ssh', 'last_notification')}


def install():
    destination = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
    changed = install_plist(destination, {'Label': LABEL,
        'ProgramArguments': ['/usr/bin/python3', str(Path(__file__).resolve()), 'once'],
        'RunAtLoad': True, 'StartInterval': 60, 'ProcessType': 'Background',
        'EnvironmentVariables': {'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'}})
    domain = f'gui/{os.getuid()}'
    loaded = subprocess.run(['launchctl', 'print', domain + '/' + LABEL], capture_output=True).returncode == 0
    if not loaded:
        subprocess.run(['launchctl', 'enable', domain + '/' + LABEL], check=True)
        subprocess.run(['launchctl', 'bootstrap', domain, str(destination)], check=True)
    return {'installed': True, 'changed': changed, 'interval_seconds': 60,
            'destination': 'Penelope only', 'model_polling': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'once', 'status'])
    args = parser.parse_args()
    require_penelope()
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == 'install':
        result = install()
    elif args.action == 'status':
        result = read_json(STATE / 'state.json', {'state': 'not observed'})
    else:
        with (STATE / 'observer.lock').open('a') as lock:
            os.chmod(STATE / 'observer.lock', 0o600)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 0
            result = tick()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, carter.Refused, OSError, subprocess.SubprocessError) as exc:
        print(f'Carter observer: {exc}', file=sys.stderr)
        sys.exit(2)
