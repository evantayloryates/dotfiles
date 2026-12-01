#!/usr/bin/env python3
"""Carter-local CI collector: GitHub App tokens in RAM, machine key in Keychain.

The only API mutation is minting this app's repository-restricted read token.
No personal GitHub token, gh CLI, 1Password session or laptop bridge at runtime.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
if not (ROOT / 'github_ci.py').exists():
    sys.path.insert(0, str(ROOT.parent / 'experiments'))
import github_ci

PERMISSIONS = {'actions': 'read', 'contents': 'read', 'metadata': 'read'}


class MachineAuth:
    def __init__(self, config, request=None, clock=time.time, signer=None):
        self.config, self.clock = config, clock
        self.request = request or self.curl
        self.signer = signer or self.native_jwt
        self.token, self.expires = None, 0
        self.minted = 0
        self.lock = threading.Lock()

    def native_jwt(self):
        result = subprocess.run([self.config['keychain_helper'], 'jwt', self.config['key_tag'],
                                 self.config['client_id']], capture_output=True, text=True, timeout=5)
        if result.returncode:
            raise github_ci.CIUnavailable('machine_signer_unavailable')
        jwt = result.stdout.strip()
        if len(jwt) > 16384 or not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', jwt):
            raise github_ci.CIUnavailable('machine_signer_invalid')
        return jwt

    @staticmethod
    def curl(method, path, authorization, data=None, timeout=8):
        # Credentials are curl config on stdin, never argv, a file or URL.
        if not re.fullmatch(r'[A-Za-z0-9_./?=&%-]+', path) or '..' in path or not path.startswith('/'):
            raise github_ci.CIUnavailable('github_path_rejected')
        if any(character in authorization for character in ('\r', '\n', '"', '\\')):
            raise github_ci.CIUnavailable('github_credential_invalid')
        options = ['url = "https://api.github.com' + path + '"',
                   'request = ' + json.dumps(method),
                   'header = ' + json.dumps('Authorization: Bearer ' + authorization),
                   'header = "Accept: application/vnd.github+json"',
                   'header = "X-GitHub-Api-Version: 2026-03-10"',
                   'user-agent = "carter-ci-collector"']
        if data is not None:
            options += ['header = "Content-Type: application/json"',
                        'data = ' + json.dumps(json.dumps(data, separators=(',', ':')))]
        try:
            result = subprocess.run(['/usr/bin/curl', '--silent', '--show-error', '--proto', '=https',
                                     '--tlsv1.2', '--max-redirs', '0', '--max-filesize', '4194304', '--connect-timeout', '4',
                                     '--max-time', str(max(1, min(8, int(timeout)))), '--config', '-',
                                     '--write-out', '\n%{http_code}'],
                                    input='\n'.join(options) + '\n', capture_output=True, text=True,
                                    timeout=10)
            if result.returncode or len(result.stdout) > 4 * 1024 * 1024:
                raise github_ci.CIUnavailable('github_transport_unavailable')
            body, status = result.stdout.rsplit('\n', 1)
            if status != '200' and not (method == 'POST' and status == '201'):
                raise github_ci.CIUnavailable('github_http_' + status)
            return json.loads(body)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise github_ci.CIUnavailable('github_transport_unavailable') from error

    def validate_installation(self, jwt):
        app = self.request('GET', '/app', jwt)
        if (not isinstance(app, dict) or app.get('id') != self.config['app_id'] or app.get('slug') != self.config['slug'] or
                app.get('owner', {}).get('login') != 'evantayloryates' or
                app.get('permissions') != PERMISSIONS):
            raise github_ci.CIUnavailable('github_app_scope_mismatch')
        install = self.request('GET', '/app/installations/' + str(self.config['installation_id']), jwt)
        if (not isinstance(install, dict) or install.get('app_id') != self.config['app_id'] or
                install.get('account', {}).get('login') != 'evantayloryates' or
                install.get('repository_selection') != 'selected' or install.get('permissions') != PERMISSIONS):
            raise github_ci.CIUnavailable('github_installation_scope_mismatch')

    def access_token(self, force=False):
        with self.lock:
            if not force and self.token and self.clock() + 120 < self.expires:
                return self.token
            jwt = self.signer()
            self.validate_installation(jwt)
            payload = {'repository_ids': [github_ci.REPOSITORY_ID], 'permissions': PERMISSIONS}
            result = self.request('POST', '/app/installations/' + str(self.config['installation_id']) + '/access_tokens', jwt, payload)
            if (not isinstance(result, dict) or result.get('permissions') != PERMISSIONS or
                    not isinstance(result.get('repositories'), list) or
                    len(result['repositories']) != 1 or not isinstance(result['repositories'][0], dict) or
                    result['repositories'][0].get('id') != github_ci.REPOSITORY_ID):
                raise github_ci.CIUnavailable('installation_token_scope_mismatch')
            token = result.get('token')
            if not isinstance(token, str) or not token or len(token) > 16384 or any(c in token for c in '\r\n"\\'):
                raise github_ci.CIUnavailable('installation_token_invalid')
            try:
                expires = datetime.datetime.fromisoformat(result['expires_at'].replace('Z', '+00:00')).timestamp()
            except (ValueError, TypeError, KeyError) as error:
                raise github_ci.CIUnavailable('installation_token_expiry_invalid') from error
            if not self.clock() + 120 < expires <= self.clock() + 3700:
                raise github_ci.CIUnavailable('installation_token_expiry_outside_policy')
            self.token, self.expires = token, expires
            self.minted += 1
            return token

    def get(self, path, deadline):
        base = 'repos/' + github_ci.REPOSITORY
        if not (path == base or path.startswith(base + '/')) or '..' in path:
            raise github_ci.CIUnavailable('repository_not_allowed')
        if deadline <= time.monotonic():
            raise github_ci.CIUnavailable('github_deadline')
        token = self.access_token()
        if deadline <= time.monotonic():
            raise github_ci.CIUnavailable('github_deadline')
        return self.request('GET', '/' + path, token, timeout=min(8, max(1, deadline - time.monotonic())))


def peer_uid(channel):
    import ctypes
    uid, gid = ctypes.c_uint(), ctypes.c_uint()
    if ctypes.CDLL(None).getpeereid(channel.fileno(), ctypes.byref(uid), ctypes.byref(gid)):
        raise github_ci.CIUnavailable('peer_identity_unavailable')
    return uid.value


def collect(config):
    auth = MachineAuth(config)
    reader = github_ci.GitHubActions(api=auth.get)
    path = Path(config['socket'])
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # A process lock makes replacing this service's stale socket safe/idempotent.
    import fcntl
    with (path.parent / 'collector.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(78)
        if path.exists():
            if not path.is_socket() or path.stat().st_uid != os.getuid():
                raise RuntimeError('refuse replacing non-owned collector path')
            path.unlink()
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(path))
        os.chmod(str(path), 0o600)
        listener.listen(4)
        listener.settimeout(1)
        stopping = threading.Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signum, lambda *_: stopping.set())
        try:
            while not stopping.is_set():
                try:
                    channel, _ = listener.accept()
                except socket.timeout:
                    continue
                with channel:
                    channel.settimeout(30)
                    try:
                        if peer_uid(channel) != os.getuid():
                            continue
                        with channel.makefile('rb') as handle:
                            message = github_ci.line_read(handle)
                        try:
                            evidence = reader.verify(message['query'])
                            reply = {'ok': True, 'evidence': evidence}
                        except github_ci.CIDenied:
                            reply = {'ok': False, 'kind': 'denied'}
                        except github_ci.CIUnavailable:
                            reply = {'ok': False, 'kind': 'unavailable'}
                        status = {'pid': os.getpid(), 'tokens_minted': auth.minted,
                                  'api_reads': reader.calls, 'last_request_ok': reply['ok'],
                                  'last_request_at': time.time()}
                        temporary = path.parent / 'status.next'
                        temporary.write_text(json.dumps(status))
                        temporary.chmod(0o600)
                        os.replace(str(temporary), str(path.parent / 'status.json'))
                        channel.sendall(json.dumps(dict(reply, id=message['id'])).encode() + b'\n')
                    except (OSError, ValueError, KeyError, TypeError, AttributeError, github_ci.CIUnavailable):
                        continue
        finally:
            listener.close()
            path.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--probe-refresh', action='store_true')
    args = parser.parse_args()
    settings = json.loads(args.config.read_text())
    if args.probe_refresh:
        access = MachineAuth(settings)
        first = access.access_token()
        second = access.access_token(force=True)
        print(json.dumps({'tokens_minted': access.minted, 'distinct_tokens': first != second,
                          'scope_verified': True}))
    else:
        collect(settings)
