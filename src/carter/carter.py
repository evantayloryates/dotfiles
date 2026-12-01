#!/usr/bin/env python3
"""Carter's client entry point and explicitly invoked server bootstrap.

Only public host metadata and public authorized keys belong in the checkout.
Private keys and per-client overrides stay in the invoking user's home.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shlex
import socket
import subprocess
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONFIG = Path.home() / '.config/carter/config.json'
KEY = Path.home() / '.ssh/carter'
SCREEN_SHARING_DOMAIN = '/Library/Preferences/com.apple.ScreenSharingServer'


class Refused(Exception):
    pass


def standard_screen_sharing_enabled():
    result = subprocess.run(['/usr/bin/defaults', 'export', SCREEN_SHARING_DOMAIN, '-'],
                            capture_output=True)
    if result.returncode:
        return False
    settings = plistlib.loads(result.stdout).get('hostSettings', {})
    return settings.get('preventHighPerformanceConnections') is True


def configure_standard_screen_sharing():
    """Run only in Carter's local setup; preserve other server host settings."""
    if platform.system() != 'Darwin' or not any(name.split('.')[0] == 'carter' for name in local_names()):
        raise Refused('Standard-only server configuration must run on Carter itself.')
    if standard_screen_sharing_enabled():
        return
    subprocess.run(['sudo', '/usr/bin/defaults', 'write', SCREEN_SHARING_DOMAIN,
                    'hostSettings', '-dict-add', 'preventHighPerformanceConnections',
                    '-bool', 'true'], check=True)
    if not standard_screen_sharing_enabled():
        raise Refused('Standard-only Screen Sharing setting did not persist.')


def capture(argv):
    result = subprocess.run(argv, text=True, capture_output=True)
    return result.stdout.strip() if result.returncode == 0 else ''


def host_config():
    config = json.loads((ROOT / 'host.json').read_text())
    if CONFIG.exists():
        local = json.loads(CONFIG.read_text())
        # Before tailnet support, setup persisted the shared LAN default.
        # Follow the shared endpoint on those clients, preserving explicit overrides.
        if local.get('host') == config.get('lan_host') and not local.get('host_explicit'):
            local.pop('host')
        config.update(local)
    host = config['host']
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]+', host) or host.startswith('-'):
        raise Refused('Invalid Carter hostname/address in configuration.')
    user = config.get('user')
    if user is not None and (not isinstance(user, str) or not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_.-]*', user)):
        raise Refused('Invalid SSH short username in configuration.')
    return config


def local_names():
    names = {socket.gethostname(), socket.getfqdn()}
    if platform.system() == 'Darwin':
        for field in ('LocalHostName', 'HostName', 'ComputerName'):
            value = capture(['/usr/sbin/scutil', '--get', field])
            if value:
                names.add(value)
    return {name.rstrip('.').lower() for name in names}


def resolve(host):
    try:
        return {ipaddress.ip_address(row[4][0].split('%')[0])
                for row in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    except socket.gaierror as exc:
        raise Refused(f'Cannot resolve Carter address {host}: {exc}') from exc


def local_addresses():
    addresses = {ipaddress.ip_address('127.0.0.1'), ipaddress.ip_address('::1')}
    # Hostname resolution alone misses a Wi-Fi or Ethernet interface on macOS.
    if platform.system() == 'Darwin':
        output = capture(['/sbin/ifconfig'])
        if not output:
            raise Refused('Cannot inspect local interfaces; refusing an unchecked connection.')
        raw = re.findall(r'\binet6?\s+([^\s]+)', output)
    elif platform.system() == 'Linux':
        output = capture(['hostname', '-I'])
        if not output:
            raise Refused('Cannot inspect local interfaces; refusing an unchecked connection.')
        raw = output.split()
    else:
        raise Refused('Self-connection checks currently support macOS and Linux clients.')
    for value in raw:
        addresses.add(ipaddress.ip_address(value.split('%')[0]))
    return addresses


def guard(config):
    names = local_names()
    if any(name.split('.')[0] == 'carter' for name in names):
        raise Refused('This machine is Carter; refusing to connect to itself.')
    if config['host'].rstrip('.').lower() in names:
        raise Refused('Carter destination is this machine; refusing to connect to itself.')
    destinations = resolve(config['host'])
    local = local_addresses()
    if any(address.is_loopback or address.is_unspecified for address in destinations) or destinations & local:
        raise Refused('Carter destination resolves to a local interface; refusing self-connection.')


def ssh_args(config, batch=True):
    guard(config)
    if not config.get('user'):
        raise Refused('Carter SSH username is not configured. Run: carter setup --user <Carter-short-username>')
    if not KEY.is_file():
        raise Refused('Missing client key. Run: carter setup --user <Carter-short-username>')
    args = ['ssh', '-F', str(ROOT / 'ssh_config')]
    if batch:
        args += ['-o', 'BatchMode=yes']
    return args + ['-l', config['user'], config['host']]


def probe(host, port):
    try:
        with socket.create_connection((host, port), timeout=3) as connection:
            connection.settimeout(3)
            banner = connection.recv(128).decode('ascii', errors='replace').strip()
            expected = 'SSH-' if port == 22 else 'RFB '
            if not banner.startswith(expected):
                return {'ready': False, 'detail': 'Port open, but expected protocol banner was absent.'}
            return {'ready': True, 'protocol': banner.splitlines()[0]}
    except OSError as exc:
        return {'ready': False, 'detail': str(exc)}


def check(config):
    guard(config)
    report = {'host': config['host'], 'user': config.get('user'),
              'ssh': probe(config['host'], 22), 'vnc': probe(config['host'], 5900)}
    report['authenticated_ssh'] = False
    if report['ssh']['ready'] and config.get('user') and KEY.is_file():
        result = subprocess.run(ssh_args(config) + ['true'], capture_output=True, text=True, timeout=20)
        report['authenticated_ssh'] = result.returncode == 0
        if result.returncode:
            report['ssh_auth_error'] = result.stderr.strip()
    print(json.dumps(report, indent=2))
    return 0 if report['authenticated_ssh'] and report['vnc']['ready'] else 1


def setup(config, user, host):
    if host:
        config['host'] = host
    if user:
        config['user'] = user
    # Validate before persisting config or generating a private key.
    if not config.get('user') or not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_.-]*', config['user']):
        raise Refused('Pass --user with the account short name printed by whoami on Carter.')
    if not re.fullmatch(r'[A-Za-z0-9_.:-]+', config['host']) or config['host'].startswith('-'):
        raise Refused('Invalid destination hostname.')
    guard(config)
    KEY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not KEY.exists():
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-f', str(KEY), '-N', '',
                        '-C', f'carter-client-{socket.gethostname()}'], check=True)
    public = Path(str(KEY) + '.pub')
    if not public.is_file():
        raise Refused('Existing private key has no public companion; left untouched.')
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    local = {'user': config['user']}
    if host or config.get('host_explicit'):
        local.update(host=config['host'], host_explicit=True)
    CONFIG.write_text(json.dumps(local, indent=2) + '\n')
    CONFIG.chmod(0o600)
    print(f'Client configured: {config["user"]}@{config["host"]}')
    print('Authorize this PUBLIC key on Carter (never copy the private key):')
    print(public.read_text().strip())


def server_setup(rename):
    if platform.system() != 'Darwin' or os.geteuid() == 0:
        raise Refused('Run server-setup on Carter as the intended logged-in macOS user, without sudo.')
    canonical = json.loads((ROOT / 'host.json').read_text())
    lan_host = canonical.get('lan_host', canonical['host'])
    if ipaddress.ip_address(lan_host) not in local_addresses():
        raise Refused(f'Server bootstrap requires Carter\'s reserved LAN address {lan_host}.')
    public_keys = [path.read_text().strip() for path in sorted((ROOT / 'authorized_keys').glob('*.pub'))]
    for key in public_keys:
        if '\n' in key or not re.fullmatch(r'ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\n]+)?', key):
            raise Refused('Invalid authorized public key in repository; no keys installed.')
    directory = Path.home() / '.ssh'
    directory.mkdir(mode=0o700, exist_ok=True)
    directory.chmod(0o700)
    authorized = directory / 'authorized_keys'
    existing = authorized.read_text() if authorized.exists() else ''
    existing_blobs = set()
    for line in existing.splitlines():
        # A key may already have from=, restrict, or forced-command options.
        # Never add an unrestricted duplicate of that existing authorization.
        try:
            fields = shlex.split(line)
        except ValueError:
            continue
        if 'ssh-ed25519' in fields:
            index = fields.index('ssh-ed25519')
            if index + 1 < len(fields):
                existing_blobs.add(fields[index + 1])
    missing = [key for key in public_keys if key.split()[1] not in existing_blobs]
    if missing:
        with authorized.open('a') as stream:
            if existing and not existing.endswith('\n'):
                stream.write('\n')
            stream.write('\n'.join(missing) + '\n')
    if authorized.exists():
        authorized.chmod(0o600)
    if rename:
        for field in ('ComputerName', 'LocalHostName', 'HostName'):
            subprocess.run(['sudo', '/usr/sbin/scutil', '--set', field, 'carter'], check=True)
    configure_standard_screen_sharing()
    print(json.dumps({'ssh_user': capture(['id', '-un']), 'hostname': socket.gethostname(),
                      'added_public_keys': len(missing), 'host': canonical['host']}, indent=2))
    print('In System Settings > General > Sharing, enable Remote Login and Screen Sharing for this account.')
    print('Use macOS account authentication for Screen Sharing; a legacy shared VNC password is unnecessary.')
    print('Then run carter check from the client. macOS permission/authentication prompts stay with the human.')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['backend']:
        return subprocess.call([sys.executable, str(ROOT / 'backend/control.py'), *argv[1:]])
    parser = argparse.ArgumentParser(description='Carter remote server access, with a self-connection guard.')
    subs = parser.add_subparsers(dest='command')
    subs.add_parser('backend', help='Versioned Carter backend status, isolated development and hot reload.')
    for name in ('check', 'status', 'public-key'):
        subs.add_parser(name)
    setup_parser = subs.add_parser('setup', help='Generate/reuse this client key and save its connection settings.')
    setup_parser.add_argument('--user')
    setup_parser.add_argument('--host')
    server = subs.add_parser('server-setup', help='Explicit local bootstrap on Carter; never run by install.sh.')
    server.add_argument('--rename', action='store_true', help='Set Carter\'s macOS names to carter (requests sudo).')
    maintenance = subs.add_parser('maintenance', help='Carter on-demand maintenance; preserves active work.')
    maintenance.add_argument('action', choices=['status', 'start', 'end'], nargs='?', default='status')
    maintenance.add_argument('--service', choices=['resource-monitor', 'screen-recorder', 'focus-monitor'])
    ssh = subs.add_parser('ssh', help='SSH login, or a command as separate arguments.')
    ssh.add_argument('args', nargs=argparse.REMAINDER)
    shell = subs.add_parser('sh', help='Run one quoted shell command over noninteractive SSH.')
    shell.add_argument('script')
    run = subs.add_parser('run', help='Run a command with safely preserved argument boundaries.')
    run.add_argument('args', nargs=argparse.REMAINDER)
    vnc = subs.add_parser('vnc', help='Open macOS Screen Sharing using account authentication.')
    vnc.add_argument('--check', action='store_true', help='Check the RFB listener without opening a desktop.')
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == 'server-setup':
        server_setup(args.rename)
        return 0
    if args.command == 'public-key':
        print(Path(str(KEY) + '.pub').read_text().strip())
        return 0
    if args.command == 'maintenance':
        values = ['python3', str(ROOT / 'server_mode.py'), 'maintenance', args.action]
        if args.service:
            values += ['--service', args.service]
        if any(name.split('.')[0] == 'carter' for name in local_names()):
            return subprocess.call(values)
        config = host_config()
        remote = ['python3', f'/Users/{config["user"]}/dotfiles/src/carter/server_mode.py',
                  'maintenance', args.action]
        if args.service:
            remote += ['--service', args.service]
        return subprocess.call(ssh_args(config) + [shlex.join(remote)])
    config = host_config()
    if args.command == 'setup':
        setup(config, args.user, args.host)
        return 0
    guard(config)
    if args.command == 'check':
        return check(config)
    if args.command == 'vnc':
        if args.check:
            result = probe(config['host'], 5900)
            print(json.dumps(result, indent=2))
            return 0 if result['ready'] else 1
        if platform.system() != 'Darwin':
            raise Refused('Opening Screen Sharing requires a macOS client; use carter vnc --check elsewhere.')
        if not config.get('user'):
            raise Refused('Set the Carter short username with carter setup --user <name>.')
        host = config['host']
        authority = f'[{host}]' if ':' in host else host
        return subprocess.call(['open', f'vnc://{quote(config["user"], safe="")}@{authority}'])
    if args.command == 'status':
        script = 'hostname; id -un; sw_vers; uptime; df -h /; pmset -g'
    elif args.command == 'sh':
        script = args.script
    else:
        values = args.args
        if values[:1] == ['--']:
            values = values[1:]
        if not values and args.command == 'run':
            raise Refused('carter run requires a remote command.')
        script = shlex.join(values) if values else None
    command = ssh_args(config, batch=script is not None)
    if script is not None:
        command.append(script)
    return subprocess.call(command)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (Refused, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'carter: {exc}', file=sys.stderr)
        sys.exit(2)
