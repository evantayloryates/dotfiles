#!/usr/bin/env python3
"""Disposable lifecycle experiment, NOT a supervisor or installer.

Only stdlib, loopback sockets, task-owned child processes and TemporaryDirectory.
No Plex, GitHub, Railway, tailnet, credentials, launchd, or production data access.
The small controller is a test model; fake time makes expiry deterministic.
Run: python3 src/carter/experiments/bundle_smoke.py
"""
import concurrent.futures
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid


def fixture():
    """Real child HTTP service with a distinct identity and writable directory."""
    digest, output, data, mode = sys.argv[2:]

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == '/health':
                if mode == 'hang':
                    time.sleep(2)
                    return
                value = {'bundle': 'wrong' if mode == 'wrong' else digest}
            elif self.path == '/write':
                Path(data, 'marker').write_text(digest)
                value = {'bundle': digest, 'directory': data}
            elif self.path == '/stream':
                body = (digest + '\n' + digest).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write((digest + '\n').encode())
                self.wfile.flush()
                time.sleep(.3)
                self.wfile.write(digest.encode())
                return
            else:
                value = {'bundle': digest}
            body = json.dumps(value).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    Path(output).write_text(json.dumps({'port': server.server_port}))
    server.serve_forever(poll_interval=.05)


def bundle(label, **overrides):
    manifest = {'schema': 1, 'contract': 1, 'label': label, 'environment': 'prod',
                'arch': platform.machine(), 'source': 'a' * 40,
                'checked_source': 'a' * 40, 'mode': 'ok'}
    manifest.update(overrides)
    content = json.dumps(manifest, sort_keys=True).encode()
    return hashlib.sha256(content).hexdigest(), content


class Model:
    """Experimental SQLite journal and process model; no external authority."""
    def __init__(self, root, clock):
        self.root, self.clock = Path(root), clock
        self.db = sqlite3.connect(str(self.root / 'journal.sqlite'), check_same_thread=False)
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS artifact (digest TEXT PRIMARY KEY, body BLOB);
          CREATE TABLE IF NOT EXISTS active (env TEXT PRIMARY KEY, digest TEXT);
          CREATE TABLE IF NOT EXISTS desired (env TEXT PRIMARY KEY, generation INTEGER, digest TEXT);
          CREATE TABLE IF NOT EXISTS lease
            (consumer TEXT PRIMARY KEY, env TEXT, digest TEXT, expires REAL);
          CREATE TABLE IF NOT EXISTS job
            (id TEXT PRIMARY KEY, owner TEXT, fence INTEGER, expires REAL, done INTEGER);
        ''')
        self.db.commit()
        self.lock = threading.RLock()
        self.processes, self.ports, self.inflight, self.inactive = {}, {}, {}, {}
        self.last_time = clock[0]

    def now(self):
        return self.clock[0]

    def active(self, env='prod'):
        with self.lock:
            row = self.db.execute('SELECT digest FROM active WHERE env=?', (env,)).fetchone()
            return row[0] if row else None

    def prepare(self, digest, content, eligible=True, storage=True, budget=True):
        # Eligibility is an injected trust decision, NOT a real CI/signature verifier.
        if not eligible or hashlib.sha256(content).hexdigest() != digest:
            raise ValueError('untrusted or corrupt candidate')
        manifest = json.loads(content)
        if (manifest['schema'] != 1 or manifest['contract'] != 1 or
                manifest['arch'] != platform.machine() or
                manifest['source'] != manifest['checked_source']):
            raise ValueError('incompatible or unchecked candidate')
        if not storage or not budget:
            raise ValueError('storage or capacity admission refused')
        with self.lock:
            self.db.execute('INSERT OR IGNORE INTO artifact VALUES (?,?)', (digest, content))
            self.db.commit()
        self.start(digest)
        return digest

    def start(self, digest):
        # Model the single-writer rule, including concurrent duplicate signals.
        with self.lock:
            self._start(digest)

    def _start(self, digest):
        existing = self.processes.get(digest)
        if existing and existing.poll() is None:
            return
        with self.lock:
            row = self.db.execute('SELECT body FROM artifact WHERE digest=?', (digest,)).fetchone()
        if not row or hashlib.sha256(row[0]).hexdigest() != digest:
            raise ValueError('cached artifact integrity failure')
        manifest = json.loads(row[0])
        data = self.root / digest
        data.mkdir(exist_ok=True)
        output = self.root / (uuid.uuid4().hex + '.ready')
        env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'TMPDIR') if k in os.environ}
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--fixture',
                                  digest, str(output), str(data), manifest['mode']],
                                 env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes[digest] = child
        try:
            deadline = time.monotonic() + 3
            while not output.exists():
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('candidate did not bind')
                time.sleep(.01)
            port = json.loads(output.read_text())['port']
            with urllib.request.urlopen('http://127.0.0.1:%d/health' % port, timeout=.2) as response:
                if json.load(response) != {'bundle': digest}:
                    raise ValueError('readiness identity mismatch')
            self.ports[digest] = port
        except Exception:
            self.stop(digest)
            raise

    def environment(self, digest):
        with self.lock:
            row = self.db.execute('SELECT body FROM artifact WHERE digest=?', (digest,)).fetchone()
        return json.loads(row[0])['environment']

    def desire(self, digest, generation, env='prod'):
        with self.lock, self.db:
            old = self.db.execute('SELECT generation,digest FROM desired WHERE env=?', (env,)).fetchone()
            if old and generation <= old[0]:
                if generation == old[0] and digest != old[1]:
                    raise ValueError('conflicting release generation')
                return False
            self.db.execute('INSERT OR REPLACE INTO desired VALUES (?,?,?)', (env, generation, digest))
            return True

    def activate(self, digest, env='prod', interrupted=False):
        if digest not in self.ports or self.processes[digest].poll() is not None:
            raise ValueError('candidate is not ready')
        if self.environment(digest) != env:
            raise ValueError('wrong candidate environment')
        old = self.active(env)
        with self.lock, self.db:
            desired = self.db.execute('SELECT digest FROM desired WHERE env=?', (env,)).fetchone()
            if desired and desired[0] != digest:
                raise ValueError('superseded candidate cannot activate')
            self.db.execute('INSERT OR REPLACE INTO active VALUES (?,?)', (env, digest))
            if interrupted:
                raise RuntimeError('simulated interruption inside transaction')
        if old and old != digest:
            self.inactive[old] = self.now()

    def reserve(self, consumer, digest, env='prod', ttl=30):
        if digest not in self.ports:
            raise ValueError('unprepared version')
        if self.environment(digest) != env:
            raise ValueError('wrong bundle environment')
        with self.lock, self.db:
            self.db.execute('INSERT OR REPLACE INTO lease VALUES (?,?,?,?)',
                            (consumer, env, digest, self.now() + ttl))
        if env == 'dev':
            self.inactive.setdefault(digest, self.now())

    def enter(self, consumer, env):
        with self.lock:
            row = self.db.execute('SELECT env,digest,expires FROM lease WHERE consumer=?',
                                  (consumer,)).fetchone()
            if not row or row[0] != env or row[2] <= self.now():
                raise ValueError('reservation expired or wrong environment')
            digest = row[1]
            child = self.processes.get(digest)
            if not child or child.poll() is not None:
                raise ValueError('pinned version unavailable; never fall back')
            self.inflight[digest] = self.inflight.get(digest, 0) + 1
            return digest, self.ports[digest]

    def leave(self, digest):
        with self.lock:
            self.inflight[digest] -= 1

    def reap(self):
        # A backward clock step must never cause destructive retirement.
        if self.now() < self.last_time:
            return []
        self.last_time = self.now()
        stopped = []
        with self.lock:
            current = {x[0] for x in self.db.execute('SELECT digest FROM active')}
            leased = {x[0] for x in self.db.execute('SELECT digest FROM lease WHERE expires>?',
                                                 (self.now(),))}
            for digest in list(self.processes):
                if (digest not in current | leased and not self.inflight.get(digest, 0) and
                        self.now() - self.inactive.get(digest, self.now()) >= 5):
                    self.stop(digest)
                    stopped.append(digest)
        return stopped

    def restore(self):
        with self.lock:
            required = {x[0] for x in self.db.execute('SELECT digest FROM active')}
            required |= {x[0] for x in self.db.execute('SELECT digest FROM lease WHERE expires>?',
                                                    (self.now(),))}
        for digest in required:
            self.start(digest)

    def claim(self, job, owner):
        with self.lock, self.db:
            row = self.db.execute('SELECT owner,fence,expires,done FROM job WHERE id=?',
                                  (job,)).fetchone()
            if row and (row[3] or row[2] > self.now()):
                return None
            fence = row[1] + 1 if row else 1
            self.db.execute('INSERT OR REPLACE INTO job VALUES (?,?,?,?,0)',
                            (job, owner, fence, self.now() + 10))
            return fence

    def complete(self, job, owner, fence):
        with self.lock, self.db:
            return self.db.execute('UPDATE job SET done=1 WHERE id=? AND owner=? AND fence=? '
                                   'AND done=0 AND expires>?',
                                   (job, owner, fence, self.now())).rowcount == 1

    def stop(self, digest):
        child = self.processes.pop(digest, None)
        self.ports.pop(digest, None)
        if child:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)

    def close(self):
        for digest in list(self.processes):
            self.stop(digest)
        self.db.close()


class Rig:
    def __init__(self, root, clock):
        self.model = Model(root, clock)
        rig = self

        class Router(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                model, digest = rig.model, None
                try:
                    env, _, path = self.path.lstrip('/').partition('/')
                    digest, port = model.enter(self.headers.get('X-Test-Consumer'), env)
                except ValueError:
                    self.send_error(503)
                    return
                try:
                    with urllib.request.urlopen('http://127.0.0.1:%d/%s' % (port, path),
                                                timeout=2) as response:
                        self.send_response(200)
                        self.send_header('Content-Length', response.headers['Content-Length'])
                        self.end_headers()
                        while True:
                            chunk = response.read(32)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except (OSError, urllib.error.URLError):
                    self.close_connection = True
                finally:
                    model.leave(digest)

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Router)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': .02}, daemon=True)
        self.thread.start()

    def read(self, consumer, env='prod', path='value'):
        request = urllib.request.Request('http://127.0.0.1:%d/%s/%s' %
                                         (self.server.server_port, env, path),
                                         headers={'X-Test-Consumer': consumer})
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.model.close()


class LifecycleSmoke(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='carter-bundle-smoke-')
        self.clock = [100.]
        self.rig = Rig(self.temp.name, self.clock)
        self.m = self.rig.model
        self.a, self.b = bundle('prod-v1'), bundle('prod-v2')
        self.m.prepare(*self.a)
        self.m.activate(self.a[0])
        self.m.reserve('old-gateway', self.a[0])

    def tearDown(self):
        children = list(self.m.processes.values())
        self.rig.close()
        self.assertTrue(all(child.poll() is not None for child in children))
        self.temp.cleanup()  # Removes only this run's scratch artifacts.

    def denied(self, consumer, env='prod'):
        try:
            self.rig.read(consumer, env=env)
        except urllib.error.HTTPError as response:
            self.assertEqual(response.code, 503)
            response.close()
        else:
            self.fail('expired, unavailable or cross-environment request was admitted')

    def test_duplicate_prepare_is_process_idempotent(self):
        pid = self.m.processes[self.a[0]].pid
        self.m.prepare(*self.a)
        self.assertEqual(pid, self.m.processes[self.a[0]].pid)

    def test_concurrent_duplicate_signals_start_one_process(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.m.prepare(*self.b), range(4)))
        self.assertEqual(results, [self.b[0]] * 4)
        self.assertEqual(set(self.m.processes), {self.a[0], self.b[0]})

    def test_newer_desired_generation_fences_slow_older_activation(self):
        third = bundle('prod-v3')
        self.m.desire(self.b[0], 2)
        self.m.prepare(*self.b)
        self.m.desire(third[0], 3)
        self.m.prepare(*third)
        self.m.activate(third[0])
        with self.assertRaises(ValueError):
            self.m.activate(self.b[0])
        self.assertFalse(self.m.desire(self.b[0], 2))
        self.assertEqual(self.m.active(), third[0])
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_overlapping_releases_route_exact_consumer_version(self):
        self.m.prepare(*self.b)
        self.m.activate(self.b[0])
        self.m.reserve('new-gateway', self.b[0])
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            old = pool.submit(self.rig.read, 'old-gateway')
            new = pool.submit(self.rig.read, 'new-gateway')
            self.assertEqual(old.result()['bundle'], self.a[0])
            self.assertEqual(new.result()['bundle'], self.b[0])

    def test_bad_hash_unchecked_source_and_unknown_contract_leave_old_serving(self):
        bad = [(self.b[0], self.b[1] + b'x'), bundle('unchecked', checked_source='b' * 40),
               bundle('future', contract=9), bundle('foreign', arch='other')]
        for candidate in bad:
            with self.assertRaises(ValueError):
                self.m.prepare(*candidate)
        with self.assertRaises(ValueError):
            self.m.prepare(*self.b, eligible=False)
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_wrong_health_identity_and_hang_never_activate(self):
        for mode in ('wrong', 'hang'):
            with self.assertRaises((ValueError, TimeoutError, OSError)):
                self.m.prepare(*bundle('bad-' + mode, mode=mode))
        self.assertEqual(self.m.active(), self.a[0])
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_interrupted_activation_rolls_back_transaction(self):
        self.m.prepare(*self.b)
        with self.assertRaises(RuntimeError):
            self.m.activate(self.b[0], interrupted=True)
        self.assertEqual(self.m.active(), self.a[0])
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_expired_lease_does_not_interrupt_inflight_stream(self):
        self.m.prepare(*self.b)
        self.m.activate(self.b[0])
        connection = http.client.HTTPConnection('127.0.0.1', self.rig.server.server_port, timeout=3)
        try:
            connection.request('GET', '/prod/stream', headers={'X-Test-Consumer': 'old-gateway'})
            response = connection.getresponse()
            self.assertEqual(response.read(32), self.a[0][:32].encode())
            self.clock[0] += 40
            self.assertEqual(self.m.reap(), [])
            self.assertIn(self.a[0], self.m.processes)
            remainder = response.read()
            self.assertTrue(remainder.endswith(self.a[0].encode()))
        finally:
            connection.close()
        deadline = time.monotonic() + 2
        while self.m.inflight.get(self.a[0], 0) and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(self.m.reap(), [self.a[0]])
        self.denied('old-gateway')

    def test_child_crash_restart_keeps_exact_version(self):
        pid = self.m.processes[self.a[0]].pid
        self.m.processes[self.a[0]].kill()
        self.m.processes[self.a[0]].wait(timeout=3)
        self.m.start(self.a[0])
        self.assertNotEqual(pid, self.m.processes[self.a[0]].pid)
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_missing_pinned_version_fails_without_silent_upgrade(self):
        self.m.prepare(*self.b)
        self.m.activate(self.b[0])
        self.m.reserve('new-gateway', self.b[0])
        self.m.stop(self.a[0])
        self.denied('old-gateway')
        self.assertEqual(self.rig.read('new-gateway')['bundle'], self.b[0])

    def test_offline_restore_and_rollback_use_cached_artifacts(self):
        self.m.prepare(*self.b)
        self.m.activate(self.b[0])
        self.m.reserve('new-gateway', self.b[0])
        self.m.close()
        self.rig.model = self.m = Model(self.temp.name, self.clock)
        self.m.restore()
        self.assertEqual(self.m.active(), self.b[0])
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])
        self.assertEqual(self.rig.read('new-gateway')['bundle'], self.b[0])
        self.m.activate(self.a[0])
        self.assertEqual(self.m.active(), self.a[0])

    def test_missing_volume_and_capacity_refuse_candidate_only(self):
        for flag in ('storage', 'budget'):
            with self.assertRaises(ValueError):
                self.m.prepare(*self.b, **{flag: False})
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_dev_storage_and_expiry_are_isolated(self):
        dev = bundle('dev-fixture', environment='dev')
        self.m.prepare(*dev)
        self.m.reserve('developer', dev[0], env='dev', ttl=5)
        prod = self.rig.read('old-gateway', path='write')
        other = self.rig.read('developer', env='dev', path='write')
        self.assertNotEqual(prod['directory'], other['directory'])
        self.denied('developer', env='prod')
        with self.assertRaises(ValueError):
            self.m.reserve('cross-environment', self.a[0], env='dev')
        self.clock[0] += 6
        self.denied('developer', env='dev')
        self.assertEqual(self.m.reap(), [dev[0]])
        self.assertEqual(self.m.active(), self.a[0])
        self.assertEqual(self.rig.read('old-gateway')['bundle'], self.a[0])

    def test_clock_regression_does_not_retire_processes(self):
        self.m.prepare(*self.b)
        self.m.activate(self.b[0])
        self.clock[0] = 50
        self.assertEqual(self.m.reap(), [])
        self.assertIn(self.a[0], self.m.processes)

    def test_job_fence_rejects_stale_or_duplicate_completion(self):
        first = self.m.claim('synthetic-job', 'old-worker')
        self.assertEqual(first, 1)
        self.assertIsNone(self.m.claim('synthetic-job', 'new-worker'))
        self.clock[0] += 11
        second = self.m.claim('synthetic-job', 'new-worker')
        self.assertEqual(second, 2)
        self.assertFalse(self.m.complete('synthetic-job', 'old-worker', first))
        self.assertTrue(self.m.complete('synthetic-job', 'new-worker', second))
        self.assertFalse(self.m.complete('synthetic-job', 'new-worker', second))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--fixture']:
        fixture()
    else:
        unittest.main(verbosity=2)
