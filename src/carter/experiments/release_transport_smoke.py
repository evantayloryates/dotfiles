#!/usr/bin/env python3
"""Synthetic signed-release and mutual-TLS experiment; NOT production auth.

Only task-owned credentials, loopback TLS and the isolated launchd fixture.
Default check evidence is an explicit fixture. The github-bridge mode instead
requires fresh read-only GitHub validation, with no fixture fallback.
Archives contain inert data; only the existing fixed fixture program executes.
"""
import argparse
import base64
import contextlib
import hashlib
import http.client
import http.server
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import uuid

import launchd_smoke as lab

REPO = 'evantayloryates/yates.live'
WORKFLOW = '.github/workflows/ci.yml'
LIMIT = 65536


class Rejected(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def require(condition, status, code):
    if not condition:
        raise Rejected(status, code)


def strict_json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('duplicate JSON field')
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError('nonfinite JSON')))


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def openssl():
    for path in ('/opt/homebrew/bin/openssl', '/usr/bin/openssl'):
        if Path(path).exists():
            return path
    raise RuntimeError('OpenSSL tool unavailable')


def crypto(*arguments):
    result = subprocess.run([openssl(), *map(str, arguments)], capture_output=True, timeout=10)
    if result.returncode:
        # These commands only generate test files; report error text, never keys.
        lines = result.stderr.decode('utf8', errors='replace').splitlines()
        diagnostic = next((line for line in reversed(lines) if 'error' in line.lower() or
                           'invalid' in line.lower() or 'unknown' in line.lower()), 'no safe diagnostic')
        raise RuntimeError('synthetic crypto %s: %s' % (arguments[0], diagnostic[:140]))


def db(root):
    connection = sqlite3.connect(str(root / 'transport.sqlite'), timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def transport_job(root, operation):
    namespace = lab.config(root)['namespace']
    destination = 'gui/%d/%s.transport' % (os.getuid(), namespace)
    if operation == 'bootstrap':
        args = ['/bin/launchctl', operation, 'gui/%d' % os.getuid(), str(root / 'transport.plist')]
    elif operation == 'kill':
        args = ['/bin/launchctl', 'kill', 'SIGKILL', destination]
    elif operation in ('print', 'bootout'):
        args = ['/bin/launchctl', operation, destination]
    else:
        raise ValueError('unsupported synthetic operation')
    result = subprocess.run(args, capture_output=True, text=True, timeout=8)
    if operation in ('bootstrap', 'kill') and result.returncode:
        raise RuntimeError('synthetic transport launchctl operation failed')
    return result


def certificates(root):
    pki = root / 'pki'
    pki.mkdir(mode=0o700)
    for authority in ('ca', 'untrusted'):
        crypto('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
               '-subj', '/CN=Synthetic-' + authority, '-keyout', pki / (authority + '.key'),
               '-out', pki / (authority + '.pem'), '-addext', 'basicConstraints=critical,CA:TRUE',
               '-addext', 'keyUsage=critical,keyCertSign,cRLSign', '-addext', 'subjectKeyIdentifier=hash')
    for serial, name in enumerate(('server', 'deployer', 'consumer', 'other', 'dev', 'rotated', 'expired', 'rogue'), 10):
        crypto('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=Synthetic-' + name,
               '-keyout', pki / (name + '.key'), '-out', pki / (name + '.csr'))
        extension = pki / (name + '.ext')
        extension.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n'
                             'subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n'
                             'extendedKeyUsage=' + ('serverAuth' if name == 'server' else 'clientAuth') + '\n' +
                             ('subjectAltName=IP:127.0.0.1,DNS:localhost\n' if name == 'server' else ''))
        authority = 'untrusted' if name == 'rogue' else 'ca'
        validity = ['-not_before', '20200101000000Z', '-not_after', '20200102000000Z'] if name == 'expired' else ['-days', '1']
        crypto('x509', '-req', '-in', pki / (name + '.csr'), '-CA', pki / (authority + '.pem'),
               '-CAkey', pki / (authority + '.key'), '-set_serial', str(serial),
               *validity, '-extfile', extension,
               '-out', pki / (name + '.pem'))
    crypto('genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', pki / 'approver.key')
    crypto('pkey', '-in', pki / 'approver.key', '-pubout', '-out', pki / 'approver.pub')
    crypto('genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', pki / 'forger.key')
    for path in pki.iterdir():
        path.chmod(0o600)


def cert_fingerprint(root, name):
    pem = (root / 'pki' / (name + '.pem')).read_text()
    return digest(ssl.PEM_cert_to_DER_cert(pem))


def signed(root, manifest, artifact, key='approver'):
    raw = encoded(manifest)
    with tempfile.TemporaryDirectory(prefix='sign-', dir=str(root)) as directory:
        source, signature = Path(directory) / 'payload', Path(directory) / 'signature'
        source.write_bytes(raw)
        crypto('dgst', '-sha256', '-sign', root / 'pki' / (key + '.key'), '-out', signature, source)
        return {'record': base64.b64encode(raw).decode(),
                'signature': base64.b64encode(signature.read_bytes()).decode(),
                'artifact': base64.b64encode(artifact).decode()}


def verify_signature(root, raw, signature):
    with tempfile.TemporaryDirectory(prefix='verify-', dir=str(root)) as directory:
        source, proof = Path(directory) / 'payload', Path(directory) / 'signature'
        source.write_bytes(raw)
        proof.write_bytes(signature)
        result = subprocess.run([openssl(), 'dgst', '-sha256', '-verify',
                                 str(root / 'pki/approver.pub'), '-signature', str(proof), str(source)],
                                capture_output=True, timeout=5)
        require(result.returncode == 0, 403, 'invalid_approval_signature')


def make_archive(files=None, kind=None, name=None):
    files = files or {'payload.txt': b'only inert synthetic fixture bytes'}
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for path, body in files.items():
            member = tarfile.TarInfo(name or path)
            member.mode, member.mtime, member.size = 0o600, 0, len(body)
            if kind:
                member.type, member.linkname, member.size = kind, '../outside', 0
            archive.addfile(member, None if kind else io.BytesIO(body))
    return output.getvalue()


def validate_archive(artifact, manifest):
    require(len(artifact) <= LIMIT and len(artifact) == manifest['artifact_size'] and
            digest(artifact) == manifest['artifact_sha256'], 422, 'artifact_digest_or_size')
    files = {}
    with tarfile.open(fileobj=io.BytesIO(artifact), mode='r:') as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            require(len(files) < 8 and member.isfile() and not member.pax_headers and
                    not member.issparse() and member.mode & 0o111 == 0,
                    422, 'unsupported_archive_member')
            require(not path.is_absolute() and member.name == str(path) and
                    not any(part in ('', '.', '..') for part in member.name.split('/')) and
                    '\\' not in member.name and re.fullmatch(r'[A-Za-z0-9_./-]{1,120}', member.name),
                    422, 'archive_path')
            require(member.name not in files and 0 <= member.size <= 8192, 422, 'archive_duplicate_or_size')
            with contextlib.closing(archive.extractfile(member)) as handle:
                body = handle.read(8193)
            require(len(body) == member.size, 422, 'archive_truncated')
            files[member.name] = body
    require(files and sum(map(len, files.values())) <= 16384 and
            {name: digest(body) for name, body in files.items()} == manifest['files'],
            422, 'archive_file_inventory')
    return files


def verify_approval(root, actor, envelope):
    require(set(envelope) == {'record', 'signature', 'artifact'}, 422, 'approval_envelope')
    raw, signature, artifact = (base64.b64decode(envelope[key], validate=True)
                                for key in ('record', 'signature', 'artifact'))
    verify_signature(root, raw, signature)
    record = strict_json(raw)
    require(set(record) == {'schema', 'repository', 'ref', 'source_sha', 'workflow', 'check',
                            'run_id', 'attempt', 'environment', 'generation', 'slot', 'platform',
                            'issued_at', 'expires_at', 'artifact_sha256', 'artifact_size', 'files'},
            422, 'approval_fields')
    require(record['schema'] == 1 and record['repository'] == REPO and record['ref'] == 'refs/heads/master' and
            record['workflow'] == WORKFLOW and record['check'] == 'required' and
            re.fullmatch(r'[a-f0-9]{40}', record['source_sha']) and
            re.fullmatch(r'[a-f0-9]{64}', record['artifact_sha256']) and
            type(record['generation']) is int and record['generation'] > 0 and
            type(record['schema']) is int and type(record['run_id']) is int and record['run_id'] > 0 and
            type(record['attempt']) is int and record['attempt'] > 0 and
            record['slot'] in ('v1', 'v2', 'dev') and record['platform'] == 'darwin-' + __import__('platform').machine(),
            422, 'approval_policy')
    require(record['environment'] == actor['environment'] and
            (record['slot'] == 'dev') == (record['environment'] == 'dev'), 403, 'wrong_environment')
    now = time.time()
    require(type(record['issued_at']) is int and type(record['expires_at']) is int and
            now - 300 <= record['issued_at'] <= now + 2 and now < record['expires_at'] <= record['issued_at'] + 300,
            403, 'approval_expired_or_future')
    files = validate_archive(artifact, record)
    ci_config = strict_json((root / 'transport.json').read_bytes())
    mode = ci_config.get('ci_mode')
    if mode in ('github-bridge', 'github-local'):
        from github_ci import bridge_query, local_query, CIDenied, CIUnavailable
        try:
            query = {key: record[key] for key in ('source_sha', 'run_id')} | {'attempt': record['attempt']}
            if mode == 'github-local':
                evidence = local_query(ci_config.get('ci_socket', ''), query)
            else:
                evidence = bridge_query(root, query)
        except CIDenied:
            raise Rejected(403, 'exact_required_check_unproven')
        except CIUnavailable:
            raise Rejected(503, 'github_validation_unavailable')
    elif mode == 'fixture':
        evidence = strict_json((root / 'verified-checks.json').read_bytes()).get(record['source_sha'])
    else:
        raise Rejected(503, 'ci_provider_not_configured')
    require(evidence and evidence['repository'] == REPO and evidence['ref'] == record['ref'] and
            evidence['workflow'] == record['workflow'] and evidence['check'] == 'required' and
            evidence['status'] == 'completed' and evidence['conclusion'] == 'success' and
            evidence['source_sha'] == record['source_sha'] and evidence['run_id'] == record['run_id'] and
            evidence['latest_attempt'] == record['attempt'], 403, 'exact_required_check_unproven')
    if mode in ('github-bridge', 'github-local'):
        lab.atomic(root / 'last-github-proof.json', {'approval_record_sha': digest(raw),
                                                   'artifact_sha256': record['artifact_sha256'],
                                                   'evidence': evidence})
    return record, raw, files


def prepare(root, actor, envelope):
    require(actor['role'] == 'deployer', 403, 'deployer_required')
    record, raw, files = verify_approval(root, actor, envelope)
    bundle = record['artifact_sha256']
    with contextlib.closing(db(root)) as connection:
        latest = connection.execute('SELECT * FROM catalog WHERE environment=?', (actor['environment'],)).fetchone()
        require(not latest or record['generation'] > latest['generation'] or
                (record['generation'] == latest['generation'] and latest['record_sha'] == digest(raw)),
                409, 'stale_or_conflicting_generation')
        occupied = connection.execute('SELECT digest FROM bundle WHERE slot=?', (record['slot'],)).fetchone()
        require(not occupied or occupied['digest'] == bundle, 409, 'immutable_slot_already_bound')
    cache = root / 'cache' / bundle
    if not cache.exists():
        with tempfile.TemporaryDirectory(prefix='extract-', dir=str(root)) as directory:
            stage = Path(directory) / 'bundle'
            stage.mkdir(mode=0o700)
            # Never extractall: validate every member before any extraction.
            for name, body in files.items():
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as handle:
                    handle.write(body)
                path.chmod(0o600)
            (root / 'cache').mkdir(exist_ok=True)
            os.rename(str(stage), str(cache))
    for name, body in files.items():
        require((cache / name).read_bytes() == body, 422, 'cached_integrity')
    specpath = root / 'artifacts' / (record['slot'] + '.json')
    spec = strict_json(specpath.read_bytes())
    spec['bundle'] = bundle
    lab.atomic(specpath, spec)
    if not lab.job(root, 'controller')['loaded']:
        lab.launch(root, 'bootstrap', 'controller')
    lab.reserve(root, 'prepare-' + record['slot'], record['slot'], seconds=120)
    health = lab.wait_for('prepared fixture not ready', lambda: lab.worker_health(root, record['slot']), timeout=8)
    require(health['bundle'] == bundle, 503, 'prepared_identity')
    with contextlib.closing(db(root)) as connection, connection:
        connection.execute('INSERT OR REPLACE INTO bundle VALUES (?,?,?,?)',
                           (bundle, record['slot'], record['environment'], digest(raw)))
        connection.execute('INSERT OR REPLACE INTO catalog VALUES (?,?,?,?)',
                           (record['environment'], record['generation'], bundle, digest(raw)))
    return {'bundle': bundle, 'generation': record['generation'], 'ready': True}


def reserve_release(root, actor, body, nonce, created):
    require(actor['role'] == 'consumer', 403, 'consumer_required')
    require(set(body) == {'bundle', 'seconds'} and type(body['seconds']) is int and 1 <= body['seconds'] <= 120,
            422, 'reservation_fields')
    with contextlib.closing(db(root)) as connection, connection:
        bundle = connection.execute('SELECT * FROM bundle WHERE digest=?', (body['bundle'],)).fetchone()
        lock = strict_json(actor['allowed_bundles'])
        require(bundle and body['bundle'] in lock and bundle['environment'] == actor['environment'],
                403, 'bundle_not_in_consumer_lock')
        lease = digest((actor['principal'] + ':' + nonce).encode())
        expires = created + body['seconds']
        connection.execute('INSERT OR IGNORE INTO lease VALUES (?,?,?,?,?)',
                           (lease, actor['principal'], body['bundle'], actor['environment'], expires))
    lab.reserve(root, 'transport-' + lease, bundle['slot'], seconds=max(0, expires - time.time()))
    if (root / 'crash-after-reserve').exists():
        (root / 'crash-after-reserve').unlink()
        os.kill(os.getpid(), signal.SIGKILL)
    return {'lease': lease, 'bundle': body['bundle'], 'expires': expires}


def activate_release(root, actor, body):
    require(actor['role'] == 'deployer' and actor['environment'] == 'prod', 403, 'deployer_required')
    require(set(body) == {'bundle', 'generation'}, 422, 'activation_fields')
    with contextlib.closing(db(root)) as connection:
        current = connection.execute("SELECT * FROM catalog WHERE environment='prod'").fetchone()
        bundle = connection.execute('SELECT * FROM bundle WHERE digest=?', (body['bundle'],)).fetchone()
    require(current and bundle and current['digest'] == body['bundle'] and
            current['generation'] == body['generation'], 409, 'activation_not_current_approval')
    if lab.active(root) != (bundle['slot'], body['generation']):
        lab.request_activation(root, bundle['slot'], body['generation'])
        lab.wait_for('activation not ready', lambda: lab.active(root) == (bundle['slot'], body['generation']), timeout=5)
    return {'bundle': body['bundle'], 'generation': body['generation'], 'active': True}


def server(root):
    settings = strict_json((root / 'transport.json').read_bytes())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(root / 'pki/server.pem'), str(root / 'pki/server.key'))
    context.load_verify_locations(str(root / 'pki/ca.pem'))
    context.verify_mode = ssl.CERT_REQUIRED
    context.verify_flags |= ssl.VERIFY_X509_STRICT

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True
        mutation = threading.Lock()
        def get_request(self):
            raw, address = self.socket.accept()
            raw.settimeout(1)
            try:
                return context.wrap_socket(raw, server_side=True), address
            except Exception:
                raw.close()
                raise
        def handle_error(self, *args):
            pass  # No request/body/credential logging in this fixture.

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *args):
            pass
        def send(self, status, value):
            body = encoded(value)
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def actor(self):
            fingerprint = digest(self.connection.getpeercert(binary_form=True))
            with contextlib.closing(db(root)) as connection:
                actor = connection.execute('SELECT * FROM identity WHERE fingerprint=? AND revoked=0',
                                           (fingerprint,)).fetchone()
            require(actor, 403, 'certificate_not_authorized')
            return dict(actor)
        def do_GET(self):
            try:
                actor = self.actor()
                require(actor['role'] == 'consumer', 403, 'consumer_required')
                route = re.fullmatch(r'/v1/leases/([a-f0-9]{64})/value', self.path)
                require(route, 404, 'route_not_supported')
                with contextlib.closing(db(root)) as connection:
                    lease = connection.execute('SELECT * FROM lease WHERE id=?', (route[1],)).fetchone()
                    require(lease and lease['principal'] == actor['principal'] and
                            lease['environment'] == actor['environment'], 403, 'lease_not_owned')
                    require(lease['digest'] in strict_json(actor['allowed_bundles']), 403, 'current_lock_removed')
                    require(lease['expires'] > time.time(), 410, 'lease_expired')
                    bundle = connection.execute('SELECT * FROM bundle WHERE digest=?', (lease['digest'],)).fetchone()
                health = lab.worker_health(root, bundle['slot'])
                require(health['bundle'] == lease['digest'], 503, 'pinned_bundle_unavailable')
                self.send(200, {'bundle': health['bundle'], 'lease': route[1]})
            except Rejected as error:
                self.send(error.status, {'error': error.code})
            except Exception:
                self.send(503, {'error': 'synthetic_dependency_unavailable'})
        def do_POST(self):
            try:
                actor = self.actor()
                require(self.path in ('/v1/prepare', '/v1/reserve', '/v1/activate'), 404, 'route_not_supported')
                require(not self.headers.get('Transfer-Encoding') and
                        self.headers.get('Content-Type') == 'application/json', 422, 'body_encoding')
                length = int(self.headers.get('Content-Length', '-1'))
                require(0 < length <= LIMIT, 413, 'body_too_large')
                raw = self.rfile.read(length)
                require(len(raw) == length, 422, 'body_truncated')
                body = strict_json(raw)
                require(type(body) is dict, 422, 'object_required')
                nonce = self.headers.get('X-Request-Id', '')
                expiry = int(self.headers.get('X-Request-Expiry', '0'))
                require(re.fullmatch(r'[a-f0-9]{32}', nonce) and time.time() - 2 <= expiry <= time.time() + 60,
                        401, 'request_expired_or_invalid')
                with self.server.mutation:
                    scope = digest(encoded({key: actor[key] for key in ('role', 'environment', 'allowed_bundles')}))
                    with contextlib.closing(db(root)) as connection, connection:
                        cached = connection.execute('SELECT * FROM nonce WHERE principal=? AND nonce=?',
                                                    (actor['principal'], nonce)).fetchone()
                        require(not cached or cached['path'] == self.path and cached['body_sha'] == digest(raw),
                                409, 'request_id_reused_for_other_operation')
                        require(not cached or cached['scope_sha'] == scope, 403, 'request_scope_changed')
                        if cached and cached['status'] is not None:
                            self.send(cached['status'], strict_json(cached['response']))
                            return
                        created = cached['created'] if cached else time.time()
                        connection.execute('INSERT OR IGNORE INTO nonce VALUES (?,?,?,?,?,?,NULL,NULL)',
                                           (actor['principal'], nonce, self.path, digest(raw), created, scope))
                    try:
                        if self.path == '/v1/prepare':
                            value = prepare(root, actor, body)
                        elif self.path == '/v1/reserve':
                            value = reserve_release(root, actor, body, nonce, created)
                        else:
                            value = activate_release(root, actor, body)
                        status = 200
                    except Rejected as error:
                        status, value = error.status, {'error': error.code}
                    except (ValueError, KeyError, TypeError, tarfile.TarError):
                        status, value = 422, {'error': 'malformed_release_or_request'}
                    # Transient provider failure must be retryable with the same
                    # ID; preserve its original timestamp instead of caching503.
                    if status < 500:
                        with contextlib.closing(db(root)) as connection, connection:
                            connection.execute('UPDATE nonce SET status=?,response=? WHERE principal=? AND nonce=?',
                                               (status, encoded(value), actor['principal'], nonce))
                    self.send(status, value)
            except Rejected as error:
                self.close_connection = True
                self.send(error.status, {'error': error.code})
            except (ValueError, TypeError):
                self.close_connection = True
                self.send(422, {'error': 'malformed_request'})

    listener = Server(('127.0.0.1', settings['port']), Handler)
    lab.atomic(root / 'transport.ready', {'pid': os.getpid(), 'port': listener.server_port})
    deadline = threading.Timer(max(.1, lab.config(root)['deadline'] - time.time()), listener.shutdown)
    deadline.daemon = True
    deadline.start()
    try:
        listener.serve_forever(poll_interval=.05)
    finally:
        deadline.cancel()
        listener.server_close()


def client_context(root, identity='consumer', ca='ca'):
    # Construct directly: never inherit SSLKEYLOGFILE and leak fixture TLS keys.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(str(root / 'pki' / (ca + '.pem')))
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if identity:
        context.load_cert_chain(str(root / 'pki' / (identity + '.pem')), str(root / 'pki' / (identity + '.key')))
    return context


def call(root, identity, method, path, value=None, nonce=None, expiry=None, raw=None, connection=None):
    port = strict_json((root / 'transport.json').read_bytes())['port']
    own = connection is None
    connection = connection or http.client.HTTPSConnection('127.0.0.1', port, context=client_context(root, identity), timeout=12)
    headers = {}
    if method == 'POST':
        headers = {'Content-Type': 'application/json', 'X-Request-Id': nonce or uuid.uuid4().hex,
                   'X-Request-Expiry': str(expiry or int(time.time() + 30))}
        raw = raw if raw is not None else encoded(value)
    try:
        connection.request(method, path, body=raw, headers=headers)
        response = connection.getresponse()
        result = response.status, strict_json(response.read())
        return result
    finally:
        if own:
            connection.close()


def record(slot, artifact, source, generation, **changes):
    value = {'schema': 1, 'repository': REPO, 'ref': 'refs/heads/master', 'source_sha': source,
             'workflow': WORKFLOW, 'check': 'required', 'run_id': 700, 'attempt': 1,
             'environment': 'dev' if slot == 'dev' else 'prod', 'generation': generation,
             'slot': slot, 'platform': 'darwin-' + __import__('platform').machine(),
             'issued_at': int(time.time()) - 1, 'expires_at': int(time.time()) + 120,
             'artifact_sha256': digest(artifact), 'artifact_size': len(artifact),
             'files': {'payload.txt': digest(b'only inert synthetic fixture bytes')}}
    value.update(changes)
    return value


def initialise_transport(root):
    lab.initialise(root)
    certificates(root)
    (root / 'transport.py').write_bytes(Path(__file__).read_bytes())
    (root / 'launchd_smoke.py').write_bytes(Path(lab.__file__).read_bytes())
    provider = Path(__file__).with_name('github_ci.py')
    if provider.exists():
        (root / 'github_ci.py').write_bytes(provider.read_bytes())
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    lab.atomic(root / 'transport.json', {'port': port, 'ci_mode': 'fixture'})
    with contextlib.closing(db(root)) as connection, connection:
        connection.execute('PRAGMA journal_mode=WAL')
        connection.executescript('''
          CREATE TABLE identity(fingerprint TEXT PRIMARY KEY,principal TEXT,role TEXT,environment TEXT,
                                allowed_bundles TEXT,revoked INTEGER);
          CREATE TABLE catalog(environment TEXT PRIMARY KEY,generation INTEGER,digest TEXT,record_sha TEXT);
          CREATE TABLE bundle(digest TEXT PRIMARY KEY,slot TEXT UNIQUE,environment TEXT,record_sha TEXT);
          CREATE TABLE lease(id TEXT PRIMARY KEY,principal TEXT,digest TEXT,environment TEXT,expires REAL);
          CREATE TABLE nonce(principal TEXT,nonce TEXT,path TEXT,body_sha TEXT,created REAL,scope_sha TEXT,status INTEGER,
                             response BLOB,PRIMARY KEY(principal,nonce));
        ''')
        for name, principal, role, environment in (
                ('deployer', 'fixture-deployer', 'deployer', 'prod'),
                ('consumer', 'railway-prod-1', 'consumer', 'prod'),
                ('rotated', 'railway-prod-1', 'consumer', 'prod'),
                ('other', 'railway-prod-2', 'consumer', 'prod'),
                ('dev', 'railway-dev-1', 'consumer', 'dev')):
            connection.execute('INSERT INTO identity VALUES (?,?,?,?,?,0)',
                               (cert_fingerprint(root, name), principal, role, environment, '[]'))
    source = 'a' * 40
    checks = {source: {'repository': REPO, 'ref': 'refs/heads/master', 'workflow': WORKFLOW,
                       'check': 'required', 'status': 'completed', 'conclusion': 'success',
                       'source_sha': source, 'run_id': 700, 'latest_attempt': 1}}
    lab.atomic(root / 'verified-checks.json', checks)
    import plistlib
    definition = {'Label': lab.config(root)['namespace'] + '.transport',
                  'ProgramArguments': [sys.executable, '-u', str(root / 'transport.py'), '--serve', str(root)],
                  'WorkingDirectory': str(root), 'RunAtLoad': True,
                  'KeepAlive': {'SuccessfulExit': False}, 'ThrottleInterval': 1, 'ExitTimeOut': 3,
                  'ProcessType': 'Background', 'StandardOutPath': str(root / 'transport.stdout'),
                  'StandardErrorPath': str(root / 'transport.stderr'),
                  'EnvironmentVariables': {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'}}
    with (root / 'transport.plist').open('wb') as handle:
        plistlib.dump(definition, handle)
    (root / 'transport.plist').chmod(0o600)


def run():
    require(sys.platform == 'darwin' and os.getuid() != 0, 400, 'run_on_macos_without_sudo')
    root = Path(tempfile.mkdtemp(prefix='carter-launchd-smoke-')).resolve()
    root.chmod(0o700)
    before = lab.production_snapshot()
    result = {'checks': [], 'source_sha256': digest(Path(__file__).read_bytes()),
              'launchd_source_sha256': digest(Path(lab.__file__).read_bytes()),
              'python': __import__('platform').python_version(), 'tls': ssl.OPENSSL_VERSION,
              'github_evidence': 'server-owned synthetic check fixture; not live GitHub CI',
              'production_before': before}
    start = time.monotonic()
    transport_pids = []
    checks = result['checks']
    def expect(status, identity, path, value=None, **kwargs):
        response, body = call(root, identity, 'POST' if value is not None or 'raw' in kwargs else 'GET',
                              path, value, **kwargs)
        assert response == status, (path, response, body.get('error'))
        return body
    try:
        initialise_transport(root)
        transport_job(root, 'bootstrap')
        def transport_ready(previous=None):
            ready = strict_json((root / 'transport.ready').read_bytes())
            current = lab.job_from_output(transport_job(root, 'print'))
            return ready if ready['pid'] == current.get('pid') and ready['pid'] != previous else None
        ready = lab.wait_for('TLS fixture did not bootstrap', transport_ready)
        transport_pids.append(ready['pid'])
        artifact = make_archive()
        v1 = record('v1', artifact, 'a' * 40, 10)
        envelope = signed(root, v1, artifact)

        for identity in (None, 'rogue', 'expired'):
            try:
                call(root, identity, 'GET', '/v1/leases/' + '0' * 64 + '/value')
            except (ssl.SSLError, OSError, http.client.HTTPException):
                pass
            else:
                raise AssertionError('TLS accepted missing, untrusted or expired client credential')
        checks.append('TLS_rejects_missing_untrusted_and_expired_client_certificates')
        for wrong_ca, wrong_host in (('untrusted', '127.0.0.1'), ('ca', 'wrong.invalid')):
            raw = socket.create_connection(('127.0.0.1', ready['port']), timeout=2)
            try:
                try:
                    secured = client_context(root, 'consumer', wrong_ca).wrap_socket(raw, server_hostname=wrong_host)
                except ssl.SSLError:
                    pass
                else:
                    secured.close()
                    raise AssertionError('client accepted invalid server trust or hostname')
            finally:
                raw.close()
        checks.append('TLS_client_validates_server_CA_and_hostname')

        expect(403, 'consumer', '/v1/prepare', envelope)
        checks.append('consumer_certificate_cannot_prepare_or_approve_code')
        forged = signed(root, v1, artifact, key='forger')
        expect(403, 'deployer', '/v1/prepare', forged)
        tampered = dict(envelope)
        changed = dict(v1, generation=99)
        tampered['record'] = base64.b64encode(encoded(changed)).decode()
        expect(403, 'deployer', '/v1/prepare', tampered)
        checks.append('unknown_signer_and_tampered_signed_record_are_denied')

        for change in ({'repository': 'untrusted/fork'}, {'ref': 'refs/pull/1/head'},
                       {'source_sha': 'b' * 40}, {'workflow': '.github/workflows/other.yml'},
                       {'expires_at': int(time.time()) - 1}):
            candidate = dict(v1, **change)
            status = 422 if 'repository' in change or 'ref' in change or 'workflow' in change else 403
            expect(status, 'deployer', '/v1/prepare', signed(root, candidate, artifact))
        checks.append('signed_wrong_repo_ref_SHA_workflow_attempt_or_expiry_is_denied')
        for change in ({'attempt': 2}, {'platform': 'linux-arm64'}, {'environment': 'dev', 'slot': 'dev'}):
            expect(422 if 'platform' in change else 403, 'deployer', '/v1/prepare',
                   signed(root, dict(v1, **change), artifact))
        evidence = strict_json((root / 'verified-checks.json').read_bytes())
        evidence['a' * 40]['conclusion'] = 'failure'
        lab.atomic(root / 'verified-checks.json', evidence)
        expect(403, 'deployer', '/v1/prepare', envelope)
        evidence['a' * 40]['conclusion'] = 'success'
        evidence['a' * 40]['latest_attempt'] = 2
        lab.atomic(root / 'verified-checks.json', evidence)
        expect(403, 'deployer', '/v1/prepare', envelope)
        evidence['a' * 40]['latest_attempt'] = 1
        lab.atomic(root / 'verified-checks.json', evidence)
        checks.append('server_owned_failed_or_newer_CI_attempt_overrides_client_claims')

        bad_artifact = dict(envelope, artifact=base64.b64encode(artifact + b'x').decode())
        expect(422, 'deployer', '/v1/prepare', bad_artifact)
        for path, kind in (('../escape', None), ('/absolute', None), ('payload.txt', tarfile.SYMTYPE),
                           ('payload.txt', tarfile.LNKTYPE), ('payload.txt', tarfile.FIFOTYPE)):
            bad = make_archive(name=path, kind=kind)
            candidate = record('v1', bad, 'a' * 40, 10)
            expect(422, 'deployer', '/v1/prepare', signed(root, candidate, bad))
        checks.append('corrupt_artifact_traversal_absolute_symlink_hardlink_and_special_file_are_denied')
        expect(422, 'deployer', '/v1/prepare', raw=b'{"record":"a","record":"b"}')
        expect(413, 'deployer', '/v1/prepare', raw=b'x' * (LIMIT + 1))
        expect(404, 'deployer', '/v1/exec', {'command': 'never executed'})
        checks.append('duplicate_JSON_oversized_body_and_arbitrary_command_route_are_denied')
        assert not lab.job(root, 'controller')['loaded'] and not lab.job(root, 'v1')['loaded']
        assert not (root / 'cache').exists()
        checks.append('all_preapproval_rejections_leave_controller_and_workers_unstarted')

        accepted = expect(200, 'deployer', '/v1/prepare', envelope)
        assert accepted['bundle'] == digest(artifact) and accepted['ready']
        assert lab.worker_health(root, 'v1')['bundle'] == digest(artifact)
        expect(200, 'deployer', '/v1/activate', {'bundle': digest(artifact), 'generation': 10})
        checks.append('valid_signature_exact_check_and_artifact_prepare_real_launchd_fixture')
        stale = signed(root, dict(v1, generation=9), artifact)
        expect(409, 'deployer', '/v1/prepare', stale)
        checks.append('durable_generation_high_water_rejects_stale_approval')
        with contextlib.closing(db(root)) as connection, connection:
            connection.execute("UPDATE identity SET allowed_bundles=? WHERE role='consumer'",
                               (json.dumps([digest(artifact)]),))
        v1pid = lab.worker_health(root, 'v1')['pid']
        cached_payload = root / 'cache' / digest(artifact) / 'payload.txt'
        cached_payload.write_bytes(b'corrupt task-owned fixture cache')
        expect(422, 'deployer', '/v1/prepare', envelope)
        assert lab.worker_health(root, 'v1')['pid'] == v1pid
        cached_payload.write_bytes(b'only inert synthetic fixture bytes')
        checks.append('tampered_cache_is_rejected_without_restarting_running_version')
        lease_request = {'bundle': digest(artifact), 'seconds': 90}
        nonce = uuid.uuid4().hex
        first = expect(200, 'consumer', '/v1/reserve', lease_request, nonce=nonce)
        duplicate = expect(200, 'consumer', '/v1/reserve', lease_request, nonce=nonce)
        assert first == duplicate
        expect(409, 'consumer', '/v1/reserve', dict(lease_request, seconds=120), nonce=nonce)
        expect(401, 'consumer', '/v1/reserve', lease_request, expiry=int(time.time()) - 10)
        checks.append('exact_request_retry_is_idempotent_changed_replay_and_expired_request_are_denied')
        route = '/v1/leases/' + first['lease'] + '/value'
        assert expect(200, 'consumer', route)['bundle'] == digest(artifact)
        expect(403, 'other', route)
        expect(403, 'dev', '/v1/reserve', lease_request)
        expect(403, 'consumer', '/v1/reserve', {'bundle': '0' * 64, 'seconds': 30})
        expect(403, 'consumer', '/v1/activate', {'bundle': digest(artifact), 'generation': 10})
        checks.append('lease_owner_environment_exact_bundle_lock_and_activation_role_are_enforced')

        port = ready['port']
        pooled = http.client.HTTPSConnection('127.0.0.1', port, context=client_context(root), timeout=5)
        try:
            assert call(root, 'consumer', 'GET', route, connection=pooled)[0] == 200
            original_socket = pooled.sock
            with contextlib.closing(db(root)) as connection, connection:
                connection.execute('UPDATE identity SET revoked=1 WHERE fingerprint=?', (cert_fingerprint(root, 'consumer'),))
            assert call(root, 'consumer', 'GET', route, connection=pooled)[0] == 403
            assert pooled.sock is original_socket and original_socket is not None
            assert expect(200, 'rotated', route)['bundle'] == digest(artifact)
            with contextlib.closing(db(root)) as connection, connection:
                connection.execute('UPDATE identity SET revoked=0 WHERE fingerprint=?', (cert_fingerprint(root, 'consumer'),))
        finally:
            pooled.close()
        checks.append('certificate_revocation_applies_on_existing_TLS_connection_rotation_preserves_principal')

        with contextlib.closing(db(root)) as connection, connection:
            connection.execute("UPDATE identity SET allowed_bundles='[]' WHERE principal='railway-prod-1'")
        expect(403, 'consumer', route)
        expect(403, 'consumer', '/v1/reserve', lease_request, nonce=nonce)
        with contextlib.closing(db(root)) as connection, connection:
            connection.execute("UPDATE identity SET allowed_bundles=? WHERE principal='railway-prod-1'",
                               (json.dumps([digest(artifact)]),))
        checks.append('current_scope_removal_denies_old_lease_and_cached_retry')

        crash_nonce = uuid.uuid4().hex
        (root / 'crash-after-reserve').touch()
        try:
            call(root, 'consumer', 'POST', '/v1/reserve', lease_request, nonce=crash_nonce)
        except (OSError, http.client.HTTPException):
            pass
        else:
            raise AssertionError('crash injection did not interrupt response')
        lease_id = digest(('railway-prod-1:' + crash_nonce).encode())
        with contextlib.closing(db(root)) as connection:
            expiry_before = connection.execute('SELECT expires FROM lease WHERE id=?', (lease_id,)).fetchone()[0]
        ready2 = lab.wait_for('transport restart failed', lambda: transport_ready(ready['pid']))
        transport_pids.append(ready2['pid'])
        recovered = expect(200, 'consumer', '/v1/reserve', lease_request, nonce=crash_nonce)
        assert recovered['expires'] == expiry_before and recovered['lease'] == lease_id
        assert lab.worker_health(root, 'v1')['pid'] == v1pid
        assert expect(200, 'consumer', route)['bundle'] == digest(artifact)
        expect(409, 'deployer', '/v1/prepare', stale)
        checks.append('transport_SIGKILL_after_mutation_recovers_retry_without_extending_lease_or_restarting_worker')

        artifact2 = make_archive({'payload.txt': b'new inert synthetic fixture bytes'})
        v2 = record('v2', artifact2, 'a' * 40, 11, files={'payload.txt': digest(b'new inert synthetic fixture bytes')})
        expect(200, 'deployer', '/v1/prepare', signed(root, v2, artifact2))
        expect(200, 'deployer', '/v1/activate', {'bundle': digest(artifact2), 'generation': 11})
        assert lab.active(root) == ('v2', 11)
        assert expect(200, 'consumer', route)['bundle'] == digest(artifact)
        expect(403, 'consumer', '/v1/reserve', {'bundle': digest(artifact2), 'seconds': 30})
        with contextlib.closing(db(root)) as connection, connection:
            connection.execute("UPDATE identity SET allowed_bundles=? WHERE principal='railway-prod-2'",
                               (json.dumps([digest(artifact2)]),))
        second_lease = expect(200, 'other', '/v1/reserve', {'bundle': digest(artifact2), 'seconds': 90})
        assert expect(200, 'other', '/v1/leases/' + second_lease['lease'] + '/value')['bundle'] == digest(artifact2)
        assert expect(200, 'consumer', route)['bundle'] == digest(artifact)
        checks.append('two_source_pinned_consumers_route_distinct_versions_without_implicit_upgrade')

        renewed_approval = dict(v1, generation=12, issued_at=int(time.time()) - 1, expires_at=int(time.time()) + 120)
        expect(200, 'deployer', '/v1/prepare', signed(root, renewed_approval, artifact))
        expect(200, 'deployer', '/v1/activate', {'bundle': digest(artifact), 'generation': 12})
        assert lab.active(root) == ('v1', 12)
        assert lab.worker_health(root, 'v1')['pid'] == v1pid
        assert expect(200, 'other', '/v1/leases/' + second_lease['lease'] + '/value')['bundle'] == digest(artifact2)
        checks.append('new_signed_rollback_generation_reuses_cached_version_and_preserves_other_pinned_consumer')

        expired_lease = expect(200, 'other', '/v1/reserve', {'bundle': digest(artifact2), 'seconds': 1})
        time.sleep(1.1)
        expect(410, 'other', '/v1/leases/' + expired_lease['lease'] + '/value')
        assert expect(200, 'consumer', route)['bundle'] == digest(artifact)
        checks.append('expired_reservation_denies_new_request_without_affecting_other_consumer')
        assert all(path.stat().st_mode & 0o777 == 0o600 for path in (root / 'pki').iterdir())
        checks.append('synthetic_private_credential_files_are_mode_0600')
        result['passed'] = True
    except Exception as error:
        result.update({'passed': False, 'failure_type': type(error).__name__, 'failure': str(error)[:180]})
        logfile = root / 'transport.stderr'
        if logfile.exists():
            with logfile.open('rb') as handle:
                handle.seek(max(0, logfile.stat().st_size - 4096))
                result['fixture_error_types'] = re.findall(r'^([A-Za-z]+Error):',
                    handle.read().decode('utf8', errors='replace'), re.M)
    finally:
        if (root / 'run.json').exists():
            transport_job(root, 'bootout')
            cleanup = lab.cleanup(root)
            cleanup['transport_label_absent'] = transport_job(root, 'print').returncode != 0
            remaining = []
            for pid in transport_pids:
                process = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
                if str(root / 'transport.py') in process.stdout:
                    remaining.append(pid)
            cleanup['transport_processes_absent'] = not remaining
            clean = cleanup['labels_absent'] and cleanup['owned_processes_absent'] and cleanup['transport_label_absent'] and not remaining
        else:
            cleanup, clean = {}, True
        result['production_after'] = lab.production_snapshot()
        result['production_unchanged'] = before == result['production_after']
        result['check_count'], result['seconds'] = len(checks), round(time.monotonic() - start, 3)
        if clean:
            shutil.rmtree(str(root))  # Only this run's generated credentials/files.
            cleanup['scratch_and_credentials_removed'] = True
        else:
            cleanup['scratch_retained_at'] = str(root)
        result['cleanup'] = cleanup
        result['passed'] = bool(result.get('passed') and clean and result['production_unchanged'])
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', type=Path)
    args = parser.parse_args()
    if args.serve:
        lab.config(args.serve)
        server(args.serve)
    else:
        sys.exit(run())
