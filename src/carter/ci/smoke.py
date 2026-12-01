#!/usr/bin/env python3
"""Carter-only live CI -> synthetic approval, with no laptop RPC or gh auth."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import socket
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'experiments'))
import github_ci_integration as live
import launchd_smoke as lab
from runtime import MachineAuth, github_ci


class Collector:
    target = 'gui/501/com.taylor.carter-ci-collector'
    def __init__(self, config):
        self.config = config
        self.socket = config['socket']
        self.plist = Path.home() / 'Library/LaunchAgents/com.taylor.carter-ci-collector.plist'
    def status(self):
        try:return json.loads((Path(self.socket).parent / 'status.json').read_text())
        except (OSError, ValueError):return {}
    @property
    def requests(self):return self.status().get('api_reads', 0)
    def pid(self):
        value = subprocess.run(['/bin/launchctl', 'print', self.target], capture_output=True, text=True)
        match = re.search(r'\bpid = (\d+)', value.stdout)
        return int(match.group(1)) if match else None
    def ready(self):
        if not self.pid():return False
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                client.settimeout(1);client.connect(self.socket)
            return True
        except OSError:return False
    def loaded(self):
        return subprocess.run(['/bin/launchctl','print',self.target],capture_output=True).returncode == 0
    def start(self):
        if not self.loaded():
            until = time.monotonic()+15
            while True:
                result = subprocess.run(['/bin/launchctl','bootstrap','gui/501',str(self.plist)],capture_output=True)
                if result.returncode == 0 or self.loaded():break
                if result.returncode != 5 or time.monotonic() >= until:raise RuntimeError('collector bootstrap failed')
                time.sleep(.1)
        lab.wait_for('collector socket unavailable', self.ready)
        return self
    def close(self):
        subprocess.run(['/bin/launchctl', 'bootout', self.target], capture_output=True, check=True)
        lab.wait_for('collector bootout incomplete', lambda:not self.loaded())
    def crash(self):
        subprocess.run(['/bin/launchctl', 'kill', 'SIGKILL', self.target], capture_output=True, check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    access = MachineAuth(config)
    reader = github_ci.GitHubActions(api=access.get)
    target = reader.select()
    report = live.integration(target, collector=Collector(config))
    report['collection_mode'] = 'Carter-native-GitHub-App-no-laptop-bridge'
    report['selection_api_reads'] = reader.calls
    report['sources'].update({name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                              for name in ('runtime.py','keychain.swift','install.py','smoke.py')})
    print(json.dumps(report), flush=True)
    raise SystemExit(0 if report['passed'] else 1)
