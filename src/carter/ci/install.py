#!/usr/bin/env python3
"""Idempotent Carter-only installation. Does not enroll keys or touch Plex."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import time

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
DEST = HOME / 'Library/Application Support/carter-ci'
LABEL = 'com.taylor.carter-ci-collector'
TAG = 'live.yates.carter.ci.github-app'


def run(args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def write(path, content, mode=0o600):
    if path.exists() and path.read_bytes() == content:
        path.chmod(mode)
        return False
    temporary = path.with_name(path.name + '.next')
    temporary.write_bytes(content)
    temporary.chmod(mode)
    os.replace(str(temporary), str(path))
    return True


def install():
    host = run(['/usr/sbin/scutil', '--get', 'LocalHostName']).strip().lower()
    if host != 'carter' or os.getuid() != 501 or HOME != Path('/Users/taylor'):
        raise RuntimeError('Carter user/host required')
    DEST.mkdir(mode=0o700, parents=True, exist_ok=True)
    DEST.chmod(0o700)
    changed = False
    helper = DEST / 'keychain-helper'
    swift = (ROOT / 'keychain.swift').read_bytes()
    existing_source = DEST / 'keychain.swift'
    swift_changed = not existing_source.exists() or existing_source.read_bytes() != swift
    if helper.exists() and swift_changed:
        if ((DEST / 'enrolled.json').exists() or
                subprocess.run([str(helper), 'probe', TAG], capture_output=True).returncode == 0):
            raise RuntimeError('enrolled signer update requires an explicit Keychain trust migration')
    if swift_changed or not helper.exists():
        # Publish the source receipt only after a successful build/sign.
        candidate_source = DEST / 'keychain.next.swift'
        candidate_source.write_bytes(swift)
        candidate_source.chmod(0o600)
        candidate = DEST / 'keychain-helper.next'
        try:
            run(['/usr/bin/xcrun', 'swiftc', str(candidate_source), '-o', str(candidate)])
            run(['/usr/bin/codesign', '--force', '--sign', '-', '--identifier',
                 'live.yates.carter.ci.keychain', str(candidate)])
            candidate.chmod(0o700)
            os.replace(str(candidate), str(helper))
            write(existing_source, swift)
            changed = True
        finally:
            candidate_source.unlink(missing_ok=True)
            candidate.unlink(missing_ok=True)
    for name, source in [('runtime.py', ROOT / 'runtime.py'),
                         ('github_ci.py', ROOT.parent / 'experiments/github_ci.py')]:
        changed = write(DEST / name, source.read_bytes()) or changed
    public = json.loads((ROOT / 'app.json').read_text())
    config = {key: public[key] for key in ('app_id', 'client_id', 'slug', 'installation_id')}
    config.update(keychain_helper=str(helper), key_tag=TAG, socket=str(DEST / 'ci.sock'))
    changed = write(DEST / 'config.json', json.dumps(config, indent=2).encode() + b'\n') or changed
    probe = subprocess.run([str(helper), 'probe', TAG], capture_output=True, text=True)
    if probe.returncode:
        print(json.dumps({'installed': False, 'prepared': True, 'enrollment_required': True,
                          'helper_sha256': hashlib.sha256(helper.read_bytes()).hexdigest()}))
        return
    agents = HOME / 'Library/LaunchAgents'
    agents.mkdir(exist_ok=True)
    plist = agents / (LABEL + '.plist')
    payload = {'Label': LABEL, 'ProgramArguments': ['/usr/bin/python3', '-B', str(DEST / 'runtime.py'),
                '--config', str(DEST / 'config.json')], 'RunAtLoad': True, 'KeepAlive': True,
               'ThrottleInterval': 10, 'Umask': 0o077,
               'StandardOutPath': str(DEST / 'collector.out.log'),
               'StandardErrorPath': str(DEST / 'collector.err.log')}
    changed = write(plist, plistlib.dumps(payload)) or changed
    target = 'gui/501/' + LABEL
    def is_loaded():
        return subprocess.run(['/bin/launchctl', 'print', target], capture_output=True).returncode == 0
    loaded = is_loaded()
    if loaded and changed:
        run(['/bin/launchctl', 'bootout', target])
        until = time.monotonic() + 15
        while is_loaded() and time.monotonic() < until:
            time.sleep(.1)
        if is_loaded():raise RuntimeError('collector unload still pending')
        loaded = False
    if not loaded:
        until = time.monotonic() + 15
        while True:
            result = subprocess.run(['/bin/launchctl', 'bootstrap', 'gui/501', str(plist)], capture_output=True)
            if result.returncode == 0 or is_loaded():break
            if result.returncode != 5 or time.monotonic() >= until:
                raise RuntimeError('collector bootstrap failed after bounded teardown wait')
            time.sleep(.1)
    print(json.dumps({'installed': True, 'changed': changed, 'label': LABEL,
                      'socket': config['socket'], 'machine_signer_without_ui': True}))


if __name__ == '__main__':
    install()
