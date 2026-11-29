#!/usr/bin/env python3
"""Carter's reversible server role. No Spotlight, private databases or secrets.

Configuration profiles are generated here, reviewed/installed in macOS Settings,
and verified separately. Writing a profile is never reported as installing it.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import uuid

from always_on import require_carter, install_plist

ROOT = Path(__file__).resolve().parent
STATE = Path.home() / '.local/state/carter-server-mode'
PROFILE_ID = 'dev.taylor.carter.server-mode'
PROBE_ID = 'dev.taylor.carter.notification-probe'
OPTIONAL = (
    'com.taylor.mcp-tokens', 'com.taylor.docker-prune',
    'com.taylor.storage-retention', 'com.taylor.claude-tmp-gc',
    'com.taylor.agent-resource-monitor', 'com.taylor.resource-focus',
    'com.taylor.btle-watch', 'com.taylor.btle-events', 'com.taylor.smart-record',
)
MAINTENANCE = {'resource-monitor': 'com.taylor.agent-resource-monitor',
               'screen-recorder': 'com.taylor.smart-record',
               'focus-monitor': 'com.taylor.resource-focus'}
# Only the passive always-on metrics sampler may be stopped during role setup.
# Active recording/diagnostic sessions are left intact and explicitly reported.
STOP_IDLE = {'com.taylor.agent-resource-monitor'}
PREFERENCES = {
    'NSGlobalDomain': {'NSQuitAlwaysKeepsWindows': False,
                      'NSAutomaticWindowAnimationsEnabled': False,
                      'com.apple.sound.beep.feedback': False,
                      'com.apple.sound.beep.volume': 0.0},
    # Disable saving/relaunch of the previous GUI session. System Events restart
    # must explicitly follow the state saving preference; its default saves anyway.
    'com.apple.loginwindow': {'TALLogoutSavesState': False, 'TALLogoutSavesStateOnLogin': False,
                            'LoginwindowLaunchesRelaunchApps': False},
    'com.apple.dock': {'show-recents': False, 'launchanim': False, 'mru-spaces': False,
                      'wvous-tl-corner': 1, 'wvous-tr-corner': 1,
                      'wvous-bl-corner': 1, 'wvous-br-corner': 1},
    'com.apple.WindowManager': {'GloballyEnabled': False, 'StandardHideWidgets': True,
                              'StageManagerHideWidgets': True,
                              'EnableStandardClickToShowDesktop': False},
    'com.apple.systemsound': {'com.apple.sound.uiaudio.enabled': False},
}


def ensure_keyboard_tuning():
    """Karabiner and the small login-time HID tuning are required maintenance UI."""
    label = 'com.taylor.keyrepeat'
    destination = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
    if not destination.exists():
        install_plist(destination, {'Label': label, 'RunAtLoad': True,
            'ProgramArguments': ['/bin/zsh', str(Path.home() / 'dotfiles/src/launchd/key-repeat.sh')]})
    target = f'gui/{os.getuid()}/{label}'
    if disabled_jobs().get(label, False):
        run(['/bin/launchctl', 'enable', target], True)
    if not job_status(label)['loaded']:
        run(['/bin/launchctl', 'bootstrap', f'gui/{os.getuid()}', destination], True)


def run(args, check=False, **kwargs):
    return subprocess.run([str(a) for a in args], text=True, capture_output=True, check=check, **kwargs)


def private_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + '.new')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')
    os.replace(temporary, path)


def read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def domain_values(domain):
    result = run(['/usr/bin/defaults', 'export', domain, '-'])
    if result.returncode:
        return {}
    return plistlib.loads(result.stdout.encode())


def write_preference(domain, key, value):
    if isinstance(value, bool):
        kind, text = '-bool', 'true' if value else 'false'
    elif isinstance(value, int):
        kind, text = '-int', str(value)
    elif isinstance(value, float):
        kind, text = '-float', str(value)
    else:
        kind, text = '-string', str(value)
    run(['/usr/bin/defaults', 'write', domain, key, kind, text], True)
    if domain_values(domain).get(key) != value:
        raise RuntimeError(f'Preference did not persist: {domain}/{key}')


def disabled_jobs():
    text = run(['/bin/launchctl', 'print-disabled', f'gui/{os.getuid()}']).stdout
    return {label: value in ('true', 'disabled') for label, value in
            re.findall(r'"([^"]+)"\s*=>\s*(true|false|enabled|disabled)', text)}


def job_status(label):
    result = run(['/bin/launchctl', 'print', f'gui/{os.getuid()}/{label}'])
    fields = {'loaded': result.returncode == 0}
    # Exactly one tab: nested resource-coalition states are not job state.
    for line in result.stdout.splitlines():
        if line.startswith('\t') and not line.startswith('\t\t'):
            pair = line.strip().split(' = ', 1)
            if len(pair) == 2 and pair[0] in ('state', 'pid', 'runs', 'last exit code'):
                fields[pair[0]] = pair[1]
    return fields


def application_ids():
    identifiers = {PROBE_ID}
    locations = [Path('/Applications'), Path.home() / 'Applications',
                 Path('/System/Applications'), Path('/System/Applications/Utilities')]
    for folder in locations:
        for app in folder.glob('*.app'):
            try:
                value = plistlib.loads((app / 'Contents/Info.plist').read_bytes()).get('CFBundleIdentifier')
                if value:
                    identifiers.add(value)
            except (OSError, plistlib.InvalidFileException):
                continue
    for app in domain_values('com.apple.ncprefs').get('apps', []):
        if isinstance(app, dict) and app.get('bundle-id'):
            identifiers.add(app['bundle-id'])
    return sorted(value for value in identifiers if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]+', value))


def payload(kind, suffix, **values):
    identifier = PROFILE_ID + suffix
    return dict(PayloadType=kind, PayloadVersion=1, PayloadIdentifier=identifier,
                PayloadUUID=str(uuid.uuid5(uuid.NAMESPACE_DNS, identifier)).upper(),
                PayloadEnabled=True, **values)


def configuration_profile(identifiers):
    notifications = [dict(BundleIdentifier=value, NotificationsEnabled=False,
                          AlertType=0, BadgesEnabled=False, SoundsEnabled=False,
                          ShowInLockScreen=False, ShowInNotificationCenter=False)
                     for value in sorted(set(identifiers))]
    return payload('Configuration', '', PayloadDisplayName='Carter Quiet Server',
        PayloadOrganization='Taylor dotfiles', PayloadScope='System',
        PayloadDescription='Suppress app notifications and unused Continuity on Carter; preserve remote maintenance and security.',
        PayloadRemovalDisallowed=False,
        PayloadContent=[payload('com.apple.notificationsettings', '.notifications',
                                PayloadDisplayName='Quiet app notifications',
                                NotificationSettings=notifications),
                        payload('com.apple.applicationaccess', '.continuity',
                                PayloadDisplayName='Unused Continuity disabled',
                                allowActivityContinuation=False, allowAirDrop=False,
                                allowAirPlayIncomingRequests=False, allowUniversalControl=False,
                                allowiPhoneMirroring=False)])


def generate_profile():
    contents = configuration_profile(application_ids())
    data = plistlib.dumps(contents, sort_keys=True)
    destination = STATE / 'Carter-Quiet-Server.mobileconfig'
    changed = not destination.exists() or destination.read_bytes() != data
    if changed:
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination.write_bytes(data)
        destination.chmod(0o600)
    return destination, hashlib.sha256(data).hexdigest(), changed


def profile_status():
    result = run(['/usr/bin/profiles', 'show', '-type', 'configuration',
                  '-identifier', PROFILE_ID, '-output', 'stdout-xml'])
    # Do not print arbitrary profile output; other payloads can contain secrets.
    try:
        data = plistlib.loads(result.stdout.encode())
    except (ValueError, plistlib.InvalidFileException):
        data = {}
    found = []
    def visit(value):
        if isinstance(value, dict):
            if (value.get('PayloadIdentifier') == PROFILE_ID or value.get('ProfileIdentifier') == PROFILE_ID
                    or value.get('spconfigprofile_profile_identifier') == PROFILE_ID):
                found.append(value)
            for nested in value.values():
                visit(nested)
        elif isinstance(value, list):
            for nested in value:
                visit(nested)
    visit(data)
    if not found:
        # Unprivileged profiles show omits system-scoped profiles. The supported
        # System Information reporter exposes their metadata; decode payloads
        # ONLY within our own known profile, never other profiles' contents.
        report = run(['/usr/sbin/system_profiler', 'SPConfigurationProfileDataType', '-xml'], timeout=30)
        try:
            visit(plistlib.loads(report.stdout.encode()))
        except (ValueError, plistlib.InvalidFileException):
            pass
    nodes = []
    def collect(value):
        if isinstance(value, dict):
            nodes.append(value)
            if (str(value.get('spconfigprofile_payload_identifier', '')).startswith(PROFILE_ID + '.')
                    and isinstance(value.get('spconfigprofile_payload_data'), str)):
                decoded = run(['/usr/bin/plutil', '-convert', 'xml1', '-o', '-', '-'],
                              input=value['spconfigprofile_payload_data'])
                try:
                    collect(plistlib.loads(decoded.stdout.encode()))
                except (ValueError, plistlib.InvalidFileException):
                    pass
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
    for own_profile in found:
        collect(own_profile)
    expected = configuration_profile(application_ids())['PayloadContent']
    def matches(actual, desired):
        # System Information's OpenStep display serializes bools/ints as
        # strings. Normalize ONLY against our known scalar schema.
        if isinstance(desired, bool):
            return actual in ((True, 1, '1') if desired else (False, 0, '0'))
        if isinstance(desired, int) and isinstance(actual, str):
            return actual == str(desired)
        return actual == desired
    actual_apps = {}
    for node in nodes:
        for item in node.get('NotificationSettings', []):
            if isinstance(item, dict) and item.get('BundleIdentifier'):
                actual_apps[item['BundleIdentifier']] = item
    missing = []
    for item in expected[0]['NotificationSettings']:
        actual = actual_apps.get(item['BundleIdentifier'], {})
        if any(key not in actual or not matches(actual[key], value) for key, value in item.items()):
            missing.append(item['BundleIdentifier'])
    restrictions = {key: value for key, value in expected[1].items() if key.startswith('allow')}
    restrictions_match = any(all(key in node and matches(node[key], value) for key, value in restrictions.items()) for node in nodes)
    current = bool(found) and not missing and restrictions_match
    return {'installed': bool(found), 'current': current, 'needs_reinstall': bool(found) and not current,
            'identifier': PROFILE_ID, 'missing_notification_ids': missing if found else [],
            'restrictions_match': restrictions_match}


def apply():
    baseline_path = STATE / 'baseline.json'
    baseline = read_json(baseline_path, {'schema': 1, 'preferences': {}, 'jobs': {}})
    for domain, desired in PREFERENCES.items():
        before = domain_values(domain)
        for key, value in desired.items():
            identity = domain + '/' + key
            if identity in baseline['preferences'] and baseline['preferences'][identity]['applied'] != value:
                baseline['preferences'][identity]['applied'] = value
                private_json(baseline_path, baseline)
            if before.get(key) == value:
                continue
            if identity not in baseline['preferences']:
                baseline['preferences'][identity] = {'domain': domain, 'key': key,
                    'existed': key in before, 'value': before.get(key), 'applied': value}
                private_json(baseline_path, baseline)
            write_preference(domain, key, value)
    disabled = disabled_jobs()
    deferred = []
    for label in OPTIONAL:
        path = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
        status = job_status(label)
        if not path.exists() and not status['loaded']:
            continue
        if label not in baseline['jobs']:
            baseline['jobs'][label] = {'disabled': disabled.get(label, False), 'loaded': status['loaded']}
            private_json(baseline_path, baseline)
        target = f'gui/{os.getuid()}/{label}'
        if not disabled.get(label, False):
            run(['/bin/launchctl', 'disable', target], True)
        if status.get('state') == 'running' and label not in STOP_IDLE:
            deferred.append(label)
        elif status['loaded']:
            run(['/bin/launchctl', 'bootout', target], True)
    ensure_keyboard_tuning()
    profile, digest, changed = generate_profile()
    runtime = Path.home() / '.venvs/dotfiles/bin/python'
    if runtime.is_file() and (Path.home() / '.codex/config.toml').is_file():
        run([runtime, ROOT.parent / 'mcps/install-client-registrations.py', '--carter-quiet', '--apply'], True)
    state = {'schema': 1, 'role': 'server', 'profile_sha256': digest,
             'profile_path': str(profile), 'profile_rewritten': changed,
             'deferred_running_jobs': deferred, 'spotlight': 'untouched'}
    private_json(STATE / 'applied.json', state)
    return audit()


def audit():
    preference_checks = {domain: {key: domain_values(domain).get(key) == value
                         for key, value in desired.items()} for domain, desired in PREFERENCES.items()}
    disabled = disabled_jobs()
    jobs = {label: dict(job_status(label), disabled=disabled.get(label, False)) for label in OPTIONAL
            if (Path.home() / 'Library/LaunchAgents' / (label + '.plist')).exists()}
    return {'role': read_json(STATE / 'applied.json', {}).get('role'),
            'preference_matches': preference_checks, 'optional_jobs': jobs,
            'keyboard_tuning': dict(job_status('com.taylor.keyrepeat'),
                                    disabled=disabled.get('com.taylor.keyrepeat', False)),
            'profile': profile_status(), 'maintenance': read_json(STATE / 'maintenance.json', {'active': False}),
            'spotlight': 'untouched', 'ui_verification': read_json(STATE / 'ui-verification.json', {})}


def maintenance(action, service=None):
    path = STATE / 'maintenance.json'
    state = read_json(path, {'active': False, 'started_services': []})
    if action == 'status':
        return dict(state, services={name: job_status(label) for name, label in MAINTENANCE.items()})
    if action == 'start':
        state['active'] = True
        state.setdefault('started_at', datetime.datetime.now(datetime.timezone.utc).isoformat())
        state.setdefault('started_services', [])
        if service:
            label = MAINTENANCE[service]
            plist = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
            if not plist.is_file():
                raise RuntimeError(f'{service} is not installed; no software was installed.')
            status = job_status(label)
            target = f'gui/{os.getuid()}/{label}'
            was_disabled = disabled_jobs().get(label, False)
            if label not in state['started_services']:
                state['started_services'].append(label)
            state['pending_operation'] = {'label': label, 'was_disabled': was_disabled}
            private_json(path, state)  # Durable ownership before changing startup.
            try:
                run(['/bin/launchctl', 'enable', target], True)
                if not status['loaded']:
                    run(['/bin/launchctl', 'bootstrap', f'gui/{os.getuid()}', plist], True)
                elif status.get('state') != 'running':
                    run(['/bin/launchctl', 'kickstart', target], True)
            except subprocess.SubprocessError:
                run(['/bin/launchctl', 'disable' if was_disabled else 'enable', target], True)
                state['pending_operation']['failed'] = True
                private_json(path, state)
                raise
            state.pop('pending_operation', None)
    elif action == 'end':
        deferred = []
        for label in state.get('started_services', []):
            target = f'gui/{os.getuid()}/{label}'
            run(['/bin/launchctl', 'disable', target], True)
            status = job_status(label)
            if status.get('state') == 'running':
                deferred.append(label)
            elif status['loaded']:
                run(['/bin/launchctl', 'bootout', target], True)
        state = {'active': False, 'started_services': [], 'deferred_running_jobs': deferred}
    private_json(path, state)
    return state


def restore():
    baseline = read_json(STATE / 'baseline.json', {})
    conflicts = []
    for item in baseline.get('preferences', {}).values():
        current = domain_values(item['domain'])
        if current.get(item['key']) != item['applied']:
            conflicts.append(item['domain'] + '/' + item['key'])
            continue
        if item['existed']:
            write_preference(item['domain'], item['key'], item['value'])
        else:
            run(['/usr/bin/defaults', 'delete', item['domain'], item['key']], True)
    for label, original in baseline.get('jobs', {}).items():
        run(['/bin/launchctl', 'disable' if original['disabled'] else 'enable',
             f'gui/{os.getuid()}/{label}'], True)
    return {'conflicts_preserved': conflicts,
            'note': 'Prior startup policy restored. No cleanup jobs started. Remove the Carter profile in Device Management to undo managed restrictions.'}


def health():
    boot = run(['/usr/sbin/sysctl', '-n', 'kern.boottime']).stdout
    match = re.search(r'sec = (\d+)', boot)
    helper = Path.home() / 'Library/Application Support/carter/lock-screen'
    return {'schema': 1, 'boot_epoch': int(match.group(1)) if match else None,
            'console_user': run(['/usr/bin/stat', '-f', '%Su', '/dev/console']).stdout.strip(),
            'screen_state': run([helper, '--status']).stdout.strip() if helper.exists() else 'unknown',
            'free_bytes': shutil.disk_usage('/').free,
            'maintenance': read_json(STATE / 'maintenance.json', {'active': False}).get('active', False),
            'server_role': read_json(STATE / 'applied.json', {}).get('role'),
            'jobs': {label: job_status(label) for label in ('com.taylor.caffeinate',
                'com.taylor.carter-lock-on-login', 'com.taylor.op-agent', 'com.taylor.tailscale-app')}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['audit', 'apply', 'verify', 'profile', 'maintenance', 'restore', 'health'])
    parser.add_argument('maintenance_action', nargs='?', choices=['status', 'start', 'end'])
    parser.add_argument('--service', choices=sorted(MAINTENANCE))
    args = parser.parse_args(argv)
    require_carter()
    if args.action == 'apply':
        result = apply()
    elif args.action == 'profile':
        path, digest, changed = generate_profile()
        result = {'path': str(path), 'sha256': digest, 'changed': changed,
                  'installed': profile_status()['installed']}
    elif args.action == 'maintenance':
        result = maintenance(args.maintenance_action or 'status', args.service)
    elif args.action == 'restore':
        result = restore()
    elif args.action == 'health':
        result = health()
    else:
        result = audit()
    print(json.dumps(result, indent=2))
    if args.action == 'verify':
        return 0 if result['profile']['current'] and all(all(v.values()) for v in result['preference_matches'].values()) and all(v['disabled'] for v in result['optional_jobs'].values()) and not result['keyboard_tuning']['disabled'] else 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Carter server role: {exc}', file=sys.stderr)
        sys.exit(2)
