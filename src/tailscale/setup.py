#!/usr/bin/env python3
"""Idempotent macOS Tailscale provisioning, with broker-only enrollment.

No auth key is logged, persisted, placed in argv, or exported to a process
environment. A healthy enrolled node never reads an enrollment credential.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'config.json'
APP = Path('/Applications/Tailscale.app')
TEAM = 'W5364U7YZB'
DOMAIN = 'io.tailscale.ipn.macsys'
LOGIN_LABEL = 'com.taylor.tailscale-app'


class SetupError(Exception):
    pass


def run(args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def checked(args, label):
    result = run(args)
    if result.returncode:
        raise SetupError(label)
    return result.stdout.strip()


def cli_env():
    return dict(os.environ, TAILSCALE_BE_CLI='1')


def runtime():
    if APP.exists():
        binary = APP / 'Contents/MacOS/Tailscale'
        if not binary.is_file():
            raise SetupError('Existing Tailscale.app is incomplete; left untouched.')
        verify_app(APP)
        return str(binary), 'app'
    alternate = Path.home() / 'Applications/Tailscale.app'
    if alternate.exists():
        raise SetupError('Tailscale exists in ~/Applications; resolve its location before adding another copy.')
    # Preserve Theo-style running daemons; do not install a competing GUI client.
    if run(['pgrep', '-x', 'tailscaled']).returncode == 0:
        for path in ('/opt/homebrew/bin/tailscale', '/usr/local/bin/tailscale'):
            if Path(path).is_file():
                return path, 'daemon'
        raise SetupError('Existing tailscaled found but its CLI is missing; no second runtime installed.')
    return None, None


def verify_app(app):
    checked(['codesign', '--verify', '--deep', '--strict', str(app)], 'Tailscale code-signature verification failed.')
    signature = run(['codesign', '-dv', '--verbose=2', str(app)])
    if signature.returncode or f'TeamIdentifier={TEAM}' not in signature.stderr.splitlines():
        raise SetupError('Existing/downloaded app is not signed by Tailscale Inc.; left untouched.')
    if f'Identifier={DOMAIN}' not in signature.stderr.splitlines():
        raise SetupError('Another Tailscale variant is installed; automatic replacement is refused.')
    checked(['spctl', '--assess', '--type', 'execute', str(app)], 'macOS Gatekeeper did not accept Tailscale; no bypass attempted.')


def install_app():
    with urllib.request.urlopen('https://pkgs.tailscale.com/stable/?mode=json', timeout=30) as response:
        metadata = json.load(response)
    filename = metadata['MacZips']['universal']
    if not re.fullmatch(r'Tailscale-[0-9.]+-macos\.zip', filename):
        raise SetupError('Unexpected official macOS download name.')
    with tempfile.TemporaryDirectory(prefix='dotfiles-tailscale-') as temporary:
        staging = Path(temporary)
        archive = staging / filename
        with urllib.request.urlopen('https://pkgs.tailscale.com/stable/' + filename, timeout=120) as response:
            with archive.open('wb') as output:
                shutil.copyfileobj(response, output)
        unpacked = staging / 'unpacked'
        checked(['ditto', '-x', '-k', str(archive), str(unpacked)], 'Could not unpack the Tailscale download.')
        apps = list(unpacked.rglob('Tailscale.app'))
        if len(apps) != 1:
            raise SetupError('Download does not contain exactly one Tailscale.app.')
        verify_app(apps[0])
        if APP.exists():
            raise SetupError('Another installer created Tailscale.app; rerun to inspect/reuse it.')
        command = ['ditto', str(apps[0]), str(APP)]
        if not os.access('/Applications', os.W_OK):
            # Normal Terminal sudo prompt belongs to the person running setup.
            if subprocess.call(['sudo', '-v']) != 0:
                raise SetupError('Administrator authorization required to install Tailscale.app.')
            command.insert(0, 'sudo')
        checked(command, 'Could not install Tailscale.app into /Applications.')
    verify_app(APP)
    print('Installed the signed standalone Tailscale app from the official stable channel.')


def onboarding_message():
    fallback = 'Tailscale is waiting for first-launch onboarding. Complete the macOS Network Extension/VPN approvals and rerun.'
    try:
        extensions = run(['/usr/bin/systemextensionsctl', 'list'], timeout=10)
    except (OSError, subprocess.SubprocessError):
        return fallback
    for line in extensions.stdout.splitlines():
        if DOMAIN + '.network-extension' in line and '[activated waiting for user]' in line:
            return ('Tailscale Network Extension is activated waiting for user. On this Mac, open '
                    'System Settings > General > Login Items & Extensions > Network Extensions, '
                    'enable Tailscale, and approve the macOS prompt. The VPN settings toggle is a separate step.')
    return fallback


def status(binary):
    try:
        result = run([binary, 'status', '--json'], env=cli_env(), timeout=15)
    except subprocess.TimeoutExpired as exc:
        raise SetupError(onboarding_message()) from exc
    try:
        data = json.loads(result.stdout)
    except (ValueError, TypeError):
        raise SetupError(onboarding_message())
    if not isinstance(data, dict) or not data.get('BackendState'):
        raise SetupError('Tailscale backend unavailable; complete macOS onboarding and rerun.')
    return data


def validate_tailnet(data, expected):
    tailnet = data.get('CurrentTailnet') or {}
    actual = tailnet.get('MagicDNSSuffix', '').rstrip('.')
    if actual and actual != expected:
        raise SetupError('This device belongs to a different tailnet; no logout or account switch attempted.')
    if data.get('BackendState') == 'Running' and actual != expected:
        raise SetupError('Running client did not identify the expected tailnet; refusing to claim readiness.')


def broker_key(config):
    # This is always the shared wrapper; never substitute brew op or cached credentials.
    broker = Path.home() / 'dotfiles/bin/op'
    if not broker.is_file():
        raise SetupError('Shared 1Password wrapper missing; run install_op_agent.sh first.')
    result = run([str(broker), 'read', config['auth_key_ref'], '--account', config['op_account']],
                 env=dict(os.environ, OP_BROKER_CALLER='dotfiles-tailscale-setup'), timeout=45)
    if result.returncode:
        raise SetupError(f'Shared 1Password broker refused credential access (exit {result.returncode}); unlock/repair it and rerun. No fallback attempted.')
    return validate_key(result.stdout)


def validate_key(value):
    value = value.strip()
    if not re.fullmatch(r'tskey-auth-[A-Za-z0-9_-]+', value):
        raise SetupError('Broker/stdin did not supply a valid Tailscale enrollment-key format.')
    return value


def summarize(data, variant):
    own = data.get('Self') or {}
    return {'backend': data.get('BackendState'), 'variant': variant,
            'tailnet': (data.get('CurrentTailnet') or {}).get('MagicDNSSuffix'),
            'dns_name': own.get('DNSName'), 'ips': own.get('TailscaleIPs', []),
            'online': own.get('Online'), 'key_expiry': own.get('KeyExpiry')}


def ensure_login_agent():
    """Own a visible user LaunchAgent instead of assuming a preference registered a helper."""
    directory = Path.home() / 'Library/LaunchAgents'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (LOGIN_LABEL + '.plist')
    payload = plistlib.dumps({'Label': LOGIN_LABEL, 'RunAtLoad': True,
                             'LimitLoadToSessionType': 'Aqua',
                             'ProgramArguments': ['/usr/bin/open', '-g', '-a', str(APP)]})
    if path.exists():
        if path.read_bytes() != payload:
            raise SetupError(f'Existing custom startup file {path} was left untouched; reconcile it before rerunning.')
    else:
        with path.open('xb') as stream:
            stream.write(payload)
        path.chmod(0o644)
    domain = f'gui/{os.getuid()}'
    # Capture output privately: launchctl print may include inherited secrets.
    if run(['launchctl', 'print', domain + '/' + LOGIN_LABEL]).returncode:
        checked(['launchctl', 'bootstrap', domain, str(path)],
                'Could not register the Tailscale login agent. Allow it under macOS Login Items and rerun; no approval bypass attempted.')


def provision(install_only=False, check_only=False, stdin_key=False):
    if platform.system() != 'Darwin':
        print('Tailscale app setup skipped on this platform.')
        return 0
    if os.geteuid() == 0:
        raise SetupError('Run Tailscale setup as the logged-in macOS user, not root.')
    config = json.loads(CONFIG.read_text())
    binary, variant = runtime()
    if not binary:
        if check_only:
            raise SetupError('Tailscale is not installed.')
        install_app()
        binary, variant = runtime()
    if variant == 'app' and not check_only:
        checked(['defaults', 'write', DOMAIN, 'TailscaleStartOnLogin', '-bool', 'true'], 'Could not configure Tailscale start at login.')
        ensure_login_agent()
        # Policy is non-secret; authentication is never written to defaults.
        if subprocess.call(['open', '-g', '-a', str(APP)]) != 0:
            raise SetupError('Tailscale app could not launch.')
    if install_only:
        print('App installed/reused; complete first Network Extension/VPN approval on this Mac, then rerun setup.')
        return 0
    data = status(binary)
    validate_tailnet(data, config['tailnet'])
    state = data.get('BackendState')
    if check_only:
        print(json.dumps(summarize(data, variant), indent=2))
        return 0 if state == 'Running' else 1
    if state in ('NeedsLogin', 'NoState'):
        key = validate_key(sys.stdin.read()) if stdin_key else broker_key(config)
        # /dev/stdin is read by Tailscale's documented file: auth-key input.
        # The key only travels via an anonymous pipe, never argv/env/disk/logs.
        args = [binary, 'up', '--auth-key=file:/dev/stdin', '--timeout=30s']
        result = run(args, input=key + '\n', env=cli_env(), timeout=45)
        del key
        if result.returncode:
            raise SetupError('Tailscale enrollment did not complete. Check key validity, macOS approval, or device approval; credential-bearing output was suppressed.')
    elif state == 'Stopped':
        result = run([binary, 'up', '--timeout=30s'], env=cli_env(), timeout=45)
        if result.returncode:
            raise SetupError('Existing Tailscale login could not reconnect; no credential was read.')
    elif state != 'Running':
        raise SetupError(f'Tailscale backend state {state}: finish device/OS approval and rerun; no reauthentication forced.')
    data = status(binary)
    validate_tailnet(data, config['tailnet'])
    if data.get('BackendState') != 'Running':
        raise SetupError('Tailscale did not reach Running state.')
    # Change only these intended fields; preserve unrelated user routing settings.
    result = run([binary, 'set', '--accept-dns=true', '--shields-up=false'], env=cli_env(), timeout=15)
    if result.returncode:
        raise SetupError('Could not apply Tailscale DNS/incoming-connection settings.')
    print(json.dumps(summarize(status(binary), variant), indent=2))
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install-only', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--auth-key-stdin', action='store_true', help='Private bootstrap transport from another machine\'s shared broker.')
    args = parser.parse_args()
    try:
        sys.exit(provision(args.install_only, args.check, args.auth_key_stdin))
    except (SetupError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        # Never display raw subprocess failures: enrollment output may include credentials.
        print('Tailscale setup: ' + str(exc) if isinstance(exc, SetupError) else 'Tailscale setup failed; check installation/permissions and retry.', file=sys.stderr)
        sys.exit(3)
