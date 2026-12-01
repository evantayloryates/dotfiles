#!/usr/bin/env python3
"""One-time personal GitHub App manifest enrollment; secrets go only to 1Password.

No account credential or PEM is written to disk, stdout, URLs or browser content.
Only public enrollment metadata is saved next to this bootstrap component.
"""
import argparse
import hmac
import html
import http.server
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
import urllib.parse
import urllib.request

ACCOUNT = '7VFHSPIKIVERNPF7AU5VCUIJII'
VAULT = 'ic3xdwmtaekbrxummdmovsojwe'
OP = '/Users/taylor/dotfiles/bin/op'
TITLE = 'Carter GitHub CI App'


def broker(args, data=None):
    env = dict(os.environ, OP_BROKER_CALLER='carter-unattended-ci-enroll')
    result = subprocess.run([OP, *args, '--account', ACCOUNT], input=data,
                            capture_output=True, text=True, env=env, timeout=60)
    if result.returncode:
        raise RuntimeError('broker request failed: exit%d' % result.returncode)
    return result.stdout


def run(receipt):
    state = secrets.token_urlsafe(32)
    status = {'phase': 'waiting'}
    conversion = threading.Lock()
    def exchange(code):
        try:
            request = urllib.request.Request('https://api.github.com/app-manifests/' + code + '/conversions',
                                             method='POST', data=b'', headers={'Accept': 'application/vnd.github+json',
                                             'User-Agent': 'carter-ci-enrollment'})
            with urllib.request.urlopen(request, timeout=20) as response:
                app = json.load(response)
            if app['owner']['login'] != 'evantayloryates' or app['permissions'] != {
                    'actions': 'read', 'contents': 'read', 'metadata': 'read'} or app.get('events'):
                raise RuntimeError('created app scope does not match requested policy')
            # JSON template on stdin; the broker's stdout is captured, never emitted.
            item = json.loads(broker(['item', 'template', 'get', 'API Credential', '--format=json']))
            item.update({'title': TITLE, 'category': 'API_CREDENTIAL'})
            for field in item['fields']:
                if field.get('id') == 'credential':
                    field['value'] = app['pem']
            if not any(field.get('id') == 'credential' for field in item['fields']):
                item['fields'].append({'id': 'credential', 'label': 'credential', 'type': 'CONCEALED', 'value': app['pem']})
            item['fields'].extend([{'id': 'app_id', 'label': 'app_id', 'type': 'STRING', 'value': str(app['id'])},
                                   {'id': 'client_id', 'label': 'client_id', 'type': 'STRING', 'value': app['client_id']},
                                   {'id': 'slug', 'label': 'slug', 'type': 'STRING', 'value': app['slug']}])
            created = json.loads(broker(['item', 'create', '-', '--vault', VAULT, '--format=json'], json.dumps(item)))
            reference = 'op://%s/%s/credential' % (VAULT, created['id'])
            recovered = broker(['read', reference])
            if not hmac.compare_digest(recovered.strip(), app['pem'].strip()):
                raise RuntimeError('escrow readback mismatch')
            public = {'app_id': app['id'], 'client_id': app['client_id'], 'slug': app['slug'],
                      'owner': app['owner']['login'], 'permissions': app['permissions'],
                      'private_key_reference': reference, 'account': ACCOUNT,
                      'installation_url': 'https://github.com/apps/%s/installations/new' % app['slug']}
            with receipt.open('x') as handle:
                json.dump(public, handle, indent=2)
                handle.write('\n')
            status.update({'phase': 'escrow_verified', **public})
        except Exception as error:
            status.update({'phase': 'failed', 'error_type': type(error).__name__})

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == '/callback':
                values = urllib.parse.parse_qs(parsed.query)
                if not hmac.compare_digest(values.get('state', [''])[0], state) or not values.get('code'):
                    self.send_error(400)
                    return
                if conversion.acquire(blocking=False):
                    status['phase'] = 'saving_credential'
                    threading.Thread(target=exchange, args=(values['code'][0],), daemon=True).start()
                # Strip the short-lived authorization code before browser inspection.
                self.send_response(303)
                self.send_header('Location', '/status')
                self.end_headers()
                return
            if parsed.path == '/start':
                manifest = {'name': 'Yates Carter CI Collector', 'url': 'https://yates.live',
                            'redirect_url': 'http://127.0.0.1:%d/callback' % server.server_port,
                            'hook_attributes': {'url': 'https://yates.live/', 'active': False},
                            'public': False, 'default_events': [],
                            'default_permissions': {'actions': 'read', 'contents': 'read', 'metadata': 'read'}}
                body = ('<h1>Carter GitHub CI</h1><p>Private, read-only Actions/Contents/Metadata. '
                        'Install only on yates.live in the next step.</p><form method="post" '
                        'action="https://github.com/settings/apps/new?state=%s">'
                        '<input type="hidden" name="manifest" value="%s">'
                        '<button>Register Carter CI App</button></form>' % (state, html.escape(json.dumps(manifest), quote=True))).encode()
                kind = 'text/html'
            else:
                body = json.dumps(status).encode()
                kind = 'application/json'
            self.send_response(200)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    print(json.dumps({'enrollment_url': 'http://127.0.0.1:%d/start' % server.server_port}), flush=True)
    server.serve_forever(poll_interval=.2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, default=Path(__file__).with_name('app.json'))
    args = parser.parse_args()
    if args.receipt.exists():
        raise SystemExit('Enrollment metadata already exists; inspect it instead of creating another app.')
    run(args.receipt)
