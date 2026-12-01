#!/usr/bin/env python3
"""Opt-in macOS launchd experiment. No production installer or network API.

Run this file explicitly; it uses only a fresh synthetic label namespace, its
own temp directory, local SQLite and 127.0.0.1. No Plex/media/credentials access.
Launchd plists are temporary, never installed in Library/LaunchAgents.
"""
import argparse
import contextlib
import fcntl
import hashlib
import http.client
import http.server
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid

NAMES = ('controller', 'v1', 'v2', 'dev', 'collision')
PRODUCTION = ('com.taylor.carter-plex', 'com.taylor.caffeinate')


def atomic(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex)
    with temporary.open('x') as handle:
        os.chmod(str(temporary), 0o600)
        json.dump(value, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(str(temporary), str(path))


def config(root):
    root = Path(root).resolve()
    value = json.loads((root / 'run.json').read_text())
    if (not root.name.startswith('carter-launchd-smoke-') or
            root.stat().st_uid != os.getuid() or
            not re.fullmatch(r'com\.taylor\.carter-synthetic\.[a-f0-9]{32}', value['namespace'])):
        raise ValueError('not an owned synthetic namespace')
    return value


def target(root, name):
    if name not in NAMES:
        raise ValueError('unknown synthetic job')
    return 'gui/%d/%s.%s' % (os.getuid(), config(root)['namespace'], name)


def launch(root, operation, name):
    destination = target(root, name)
    if operation == 'bootstrap':
        args = ['/bin/launchctl', operation, 'gui/%d' % os.getuid(), str(Path(root) / (name + '.plist'))]
    elif operation == 'kill':
        args = ['/bin/launchctl', 'kill', 'SIGKILL', destination]
    elif operation in ('print', 'bootout'):
        args = ['/bin/launchctl', operation, destination]
    else:
        raise ValueError('unsupported synthetic operation')
    result = subprocess.run(args, capture_output=True, text=True, timeout=8)
    if operation in ('bootstrap', 'kill') and result.returncode:
        raise RuntimeError('synthetic %s failed: exit %d' % (operation, result.returncode))
    return result


def job_from_output(result):
    value = {'loaded': result.returncode == 0}
    for line in result.stdout.splitlines():
        key, separator, content = line.strip().partition(' = ')
        if separator and key in ('state', 'pid', 'runs', 'last exit code') and key not in value:
            value[key] = content
    if 'pid' in value:
        value['pid'] = int(value['pid'])
    return value


def job(root, name):
    return job_from_output(launch(root, 'print', name))


def production_snapshot():
    # Read only these two labels. Never signal, load, unload or edit them.
    return {name: job_from_output(subprocess.run(
        ['/bin/launchctl', 'print', 'gui/%d/%s' % (os.getuid(), name)],
        capture_output=True, text=True, timeout=8)) for name in PRODUCTION}


def database(root):
    connection = sqlite3.connect(str(Path(root) / 'journal.sqlite'), timeout=3)
    connection.execute('PRAGMA busy_timeout=3000')
    return connection


def event(root, kind, name='', pid=0):
    with contextlib.closing(database(root)) as connection, connection:
        connection.execute('INSERT INTO event(kind,name,pid,at) VALUES (?,?,?,?)',
                           (kind, name, pid, time.time()))


def event_count(root, kind, name=None):
    with contextlib.closing(database(root)) as connection:
        if name:
            return connection.execute('SELECT count(*) FROM event WHERE kind=? AND name=?',
                                      (kind, name)).fetchone()[0]
        return connection.execute('SELECT count(*) FROM event WHERE kind=?', (kind,)).fetchone()[0]


def active(root):
    with contextlib.closing(database(root)) as connection:
        return connection.execute("SELECT name,generation FROM active WHERE env='prod'").fetchone()


def reserve(root, consumer, name, seconds=120):
    if name not in NAMES[1:]:
        raise ValueError('not a fixture')
    with contextlib.closing(database(root)) as connection, connection:
        connection.execute('INSERT OR REPLACE INTO lease VALUES (?,?,?)',
                           (consumer, name, time.time() + seconds))


def get_json(port, path='/health'):
    with urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=.3) as response:
        return json.load(response)


def worker_health(root, name, info=None):
    info = info or job(root, name)
    ready = json.loads((Path(root) / (name + '.ready')).read_text())
    spec = json.loads((Path(root) / 'artifacts' / (name + '.json')).read_text())
    if ready['pid'] != info.get('pid'):
        raise ValueError('stale readiness process')
    result = get_json(ready['port'])
    if any(result.get(key) != value for key, value in
           {'bundle': spec['bundle'], 'instance': spec['instance'], 'pid': ready['pid']}.items()):
        raise ValueError('wrong readiness identity')
    return result


def worker(root, name):
    root = Path(root)
    settings = config(root)
    spec = json.loads((root / 'artifacts' / (name + '.json')).read_text())
    if time.time() >= settings['deadline']:
        return
    state_lock = threading.Lock()
    state = {'requests': 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == '/health' and (root / (name + '.hang')).exists():
                time.sleep(6)  # Only synthetic health; controller must detect it.
                return
            if self.path == '/stream':
                with state_lock:
                    state['requests'] += 1
                first = (spec['bundle'] + '\n').encode()
                last = spec['bundle'].encode()
                try:
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(first) + len(last)))
                    self.end_headers()
                    self.wfile.write(first)
                    self.wfile.flush()
                    until = min(settings['deadline'], time.time() + 35)
                    while not (root / (name + '.release')).exists() and time.time() < until:
                        time.sleep(.03)
                    self.wfile.write(last)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    with state_lock:
                        state['requests'] -= 1
                return
            if self.path == '/mark':
                data = root / 'data' / spec['environment'] / name
                data.mkdir(parents=True, exist_ok=True)
                (data / 'marker').write_text(spec['bundle'])
            with state_lock:
                value = {'bundle': spec['bundle'], 'instance': spec['instance'],
                         'pid': os.getpid(), 'pgid': os.getpgrp(),
                         'inflight': state['requests'], 'port': server.server_port}
            body = json.dumps(value).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', spec['port']), Handler)
    server.daemon_threads = True
    atomic(root / (name + '.ready'), {'pid': os.getpid(), 'port': server.server_port})
    timer = threading.Timer(max(0.1, settings['deadline'] - time.time()), server.shutdown)
    timer.daemon = True
    timer.start()
    try:
        server.serve_forever(poll_interval=.1)
    finally:
        timer.cancel()
        server.server_close()


def activation(root):
    command = root / 'activate.json'
    if not command.exists():
        return
    request = json.loads(command.read_text())
    if request['controller'] != os.getpid():
        # Fault-injection commands are bound to one controller incarnation.
        event(root, 'stale-command')
        command.unlink()
        return
    name = request['name']
    try:
        worker_health(root, name)
    except (OSError, ValueError):
        event(root, 'activation-refused', name)
        command.unlink()
        return
    with contextlib.closing(database(root)) as connection, connection:
        connection.execute('BEGIN IMMEDIATE')
        current = connection.execute("SELECT generation FROM active WHERE env='prod'").fetchone()[0]
        if request['generation'] <= current:
            raise ValueError('stale activation generation')
        connection.execute("UPDATE active SET name=?,generation=? WHERE env='prod'",
                           (name, request['generation']))
        if (root / 'pause-transaction').exists():
            atomic(root / 'transaction-open', {'pid': os.getpid()})
            until = time.monotonic() + 10
            while (root / 'pause-transaction').exists() and time.monotonic() < until:
                time.sleep(.03)
        connection.commit()
    command.unlink()
    event(root, 'activate', name)


def controller(root):
    root = Path(root)
    settings = config(root)
    with (root / 'controller.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 78
        event(root, 'controller-start', pid=os.getpid())
        failures, seen, idle = {}, {}, {}
        sequence = 0
        while time.time() < settings['deadline']:
            with contextlib.closing(database(root)) as connection:
                required = {x[0] for x in connection.execute('SELECT name FROM active')}
                required |= {x[0] for x in connection.execute('SELECT name FROM lease WHERE expires>?',
                                                             (time.time(),))}
            status = {}
            for name in NAMES[1:]:
                info = job(root, name)
                if name in required and not info['loaded']:
                    launch(root, 'bootstrap', name)
                    event(root, 'bootstrap', name)
                    info = job(root, name)
                if not info['loaded']:
                    continue
                pid = info.get('pid', 0)
                if seen.get(name, (None,))[0] != pid:
                    seen[name] = (pid, time.monotonic())
                    failures[name] = 0
                    if pid:
                        event(root, 'worker-observed', name, pid)
                health = None
                try:
                    health = worker_health(root, name, info)
                    failures[name] = 0
                except (OSError, ValueError):
                    if time.monotonic() - seen[name][1] > .7:
                        failures[name] = failures.get(name, 0) + 1
                status[name] = {'ready': bool(health), 'pid': pid,
                                'inflight': health['inflight'] if health else None}
                if name not in required:
                    if health and health['inflight'] == 0 or not pid:
                        idle.setdefault(name, time.monotonic())
                        if time.monotonic() - idle[name] > .5:
                            launch(root, 'bootout', name)
                            event(root, 'retire', name)
                    else:
                        idle.pop(name, None)  # Unknown activity is not proof of idle.
                else:
                    idle.pop(name, None)
                    if pid and failures.get(name, 0) >= 3:
                        launch(root, 'kill', name)
                        event(root, 'watchdog', name, pid)
                        failures[name] = 0
            activation(root)
            sequence += 1
            atomic(root / 'controller.ready', {'pid': os.getpid(), 'pgid': os.getpgrp(),
                                               'sequence': sequence, 'workers': status})
            time.sleep(.08)
        # A bounded safety expiry stops only this run's jobs. SuccessfulExit=false
        # means timed-out fixture processes exiting normally do not restart forever.
        for name in NAMES[1:]:
            launch(root, 'bootout', name)
        return 0


def wait_for(description, callback, timeout=20):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        try:
            value = callback()
            if value:
                return value
        except (OSError, ValueError, KeyError, TypeError):
            pass
        time.sleep(.07)
    raise AssertionError(description)


def controller_ready(root, previous=None):
    value = json.loads((root / 'controller.ready').read_text())
    current = job(root, 'controller')
    if value['pid'] != current.get('pid') or value['pid'] == previous:
        return None
    return value


def request_activation(root, name, generation):
    atomic(root / 'activate.json', {'name': name, 'generation': generation,
                                   'controller': controller_ready(root)['pid']})


def initialise(root):
    source = Path(__file__).read_bytes()
    (root / 'fixture.py').write_bytes(source)
    os.chmod(str(root / 'fixture.py'), 0o600)
    atomic(root / 'run.json', {'namespace': 'com.taylor.carter-synthetic.' + uuid.uuid4().hex,
                              'deadline': time.time() + 240, 'source_sha256': hashlib.sha256(source).hexdigest()})
    (root / 'artifacts').mkdir()
    with contextlib.closing(database(root)) as connection, connection:
        connection.execute('PRAGMA journal_mode=WAL')
        connection.execute('PRAGMA synchronous=FULL')
        connection.executescript('''
          CREATE TABLE active (env TEXT PRIMARY KEY,name TEXT,generation INTEGER);
          CREATE TABLE lease (consumer TEXT PRIMARY KEY,name TEXT,expires REAL);
          CREATE TABLE event (id INTEGER PRIMARY KEY,kind TEXT,name TEXT,pid INTEGER,at REAL);
          INSERT INTO active VALUES ('prod','v1',1);
        ''')
    reserve(root, 'old-gateway', 'v1')
    for name in NAMES:
        if job(root, name)['loaded']:
            raise ValueError('fresh namespace unexpectedly exists')
        args = [sys.executable, '-u', str(root / 'fixture.py'), '--mode',
                'controller' if name == 'controller' else 'worker', '--root', str(root)]
        if name != 'controller':
            args += ['--name', name]
            atomic(root / 'artifacts' / (name + '.json'), {
                'bundle': hashlib.sha256(('fixture-' + name).encode()).hexdigest(),
                'instance': uuid.uuid4().hex, 'port': 0,
                'environment': 'dev' if name == 'dev' else 'prod'})
        definition = {'Label': target(root, name).split('/', 2)[2], 'ProgramArguments': args,
                      'RunAtLoad': True, 'KeepAlive': {'SuccessfulExit': False},
                      'ThrottleInterval': 1, 'ExitTimeOut': 3,
                      'ProcessType': 'Background', 'WorkingDirectory': str(root),
                      'StandardOutPath': str(root / (name + '.stdout')),
                      'StandardErrorPath': str(root / (name + '.stderr')),
                      'EnvironmentVariables': {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'}}
        with (root / (name + '.plist')).open('wb') as handle:
            plistlib.dump(definition, handle)
        os.chmod(str(root / (name + '.plist')), 0o600)


def cleanup(root):
    pids = set()
    with contextlib.closing(database(root)) as connection:
        pids.update(row[0] for row in connection.execute('SELECT DISTINCT pid FROM event WHERE pid>0'))
    for name in NAMES:
        pid = job(root, name).get('pid')
        if pid:
            pids.add(pid)
    # Controller first, preventing it from recreating a version during teardown.
    for name in NAMES:
        launch(root, 'bootout', name)
    remaining = [name for name in NAMES if job(root, name)['loaded']]
    def owned_processes():
        found = []
        for pid in pids:
            result = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'command='],
                                    capture_output=True, text=True, timeout=3)
            # Check identity; a recycled PID belonging to another app is not ours.
            if str(Path(root) / 'fixture.py') in result.stdout:
                found.append(pid)
        return found
    left = owned_processes()
    until = time.monotonic() + 3
    while left and time.monotonic() < until:
        time.sleep(.1)
        left = owned_processes()
    return {'labels_absent': not remaining, 'remaining_labels': remaining,
            'owned_processes_absent': not left, 'remaining_owned_pids': left}


def run_smoke():
    if platform.system() != 'Darwin' or os.getuid() == 0:
        raise RuntimeError('Run explicitly on macOS as the logged-in user, without sudo')
    before = production_snapshot()
    root = Path(tempfile.mkdtemp(prefix='carter-launchd-smoke-')).resolve()
    os.chmod(str(root), 0o700)
    result = {'machine': platform.machine(), 'python': platform.python_version(), 'checks': [],
              'production_before': before, 'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    started = time.monotonic()
    connection = None
    try:
        initialise(root)
        launch(root, 'bootstrap', 'controller')
        initial = wait_for('controller did not bootstrap', lambda: controller_ready(root))
        first = wait_for('v1 not ready', lambda: worker_health(root, 'v1'))
        assert first['pgid'] != initial['pgid'], 'worker shares controller process group'
        result['checks'].append('independent_launchd_jobs_and_process_groups')

        sequence = initial['sequence']
        wait_for('reconcile did not advance', lambda: controller_ready(root)['sequence'] > sequence + 2)
        assert worker_health(root, 'v1')['pid'] == first['pid']
        assert event_count(root, 'bootstrap', 'v1') == 1
        result['checks'].append('idempotent_reconciliation_keeps_worker_pid')

        competing = subprocess.run([sys.executable, str(root / 'fixture.py'), '--mode',
                                   'controller', '--root', str(root)],
                                  capture_output=True, timeout=4)
        assert competing.returncode == 78, 'second controller acquired the same namespace'
        assert controller_ready(root)['pid'] == initial['pid']
        assert worker_health(root, 'v1')['pid'] == first['pid']
        result['checks'].append('second_controller_is_excluded_by_process_lock')

        reserve(root, 'new-gateway', 'v2')
        second = wait_for('v2 not ready', lambda: worker_health(root, 'v2'))
        request_activation(root, 'v2', 2)
        wait_for('v2 did not activate', lambda: active(root) == ('v2', 2))
        assert worker_health(root, 'v1')['bundle'] == first['bundle']
        assert worker_health(root, 'v2')['bundle'] == second['bundle']
        result['checks'].append('overlapping_versions_keep_exact_identity')

        connection = http.client.HTTPConnection('127.0.0.1', first['port'], timeout=35)
        connection.request('GET', '/stream')
        response = connection.getresponse()
        assert response.status == 200 and response.readline() == (first['bundle'] + '\n').encode()
        reserve(root, 'old-gateway', 'v1', seconds=-1)
        old_expiry = None
        with contextlib.closing(database(root)) as db:
            old_expiry = db.execute("SELECT expires FROM lease WHERE consumer='old-gateway'").fetchone()[0]
        previous = controller_ready(root)['pid']
        launch(root, 'kill', 'controller')
        recovered = wait_for('launchd did not restart controller', lambda: controller_ready(root, previous))
        result['controller_stream_recovery'] = {'before': previous, 'after': recovered['pid'],
                                                'worker_v1': first['pid'], 'worker_v2': second['pid']}
        assert worker_health(root, 'v1')['pid'] == first['pid']
        assert worker_health(root, 'v1')['inflight'] == 1
        assert worker_health(root, 'v2')['pid'] == second['pid']
        assert event_count(root, 'bootstrap', 'v1') == 1 and event_count(root, 'bootstrap', 'v2') == 1
        with contextlib.closing(database(root)) as db:
            assert db.execute("SELECT expires FROM lease WHERE consumer='old-gateway'").fetchone()[0] == old_expiry
        assert active(root) == ('v2', 2)
        (root / 'v1.release').touch()
        assert response.read() == first['bundle'].encode()
        result['controller_stream_recovery']['stream_body_complete'] = True
        connection.close()
        connection = None
        result['checks'].append('controller_SIGKILL_adopts_live_workers_and_preserves_stream_and_lease')
        wait_for('drained v1 did not retire', lambda: not job(root, 'v1')['loaded'])
        assert (root / 'artifacts/v1.json').exists()
        result['checks'].append('expired_lease_retires_only_after_stream_drains_without_deleting_artifact')

        launch(root, 'kill', 'v2')
        replacement = wait_for('launchd did not restart v2',
                               lambda: (lambda h: h if h['pid'] != second['pid'] else None)(worker_health(root, 'v2')))
        assert replacement['bundle'] == second['bundle']
        result['worker_crash_recovery'] = {'before': second['pid'], 'after': replacement['pid']}
        assert controller_ready(root)['pid'] == recovered['pid']
        result['checks'].append('worker_SIGKILL_restarts_exact_version_independently')

        watchdogs = event_count(root, 'watchdog', 'v2')
        (root / 'v2.hang').touch()
        wait_for('watchdog missed hung health', lambda: event_count(root, 'watchdog', 'v2') > watchdogs)
        (root / 'v2.hang').unlink()
        healthy = wait_for('worker did not recover from health hang',
                           lambda: (lambda h: h if h['pid'] != replacement['pid'] else None)(worker_health(root, 'v2')))
        assert controller_ready(root)['pid'] == recovered['pid']
        assert active(root) == ('v2', 2)
        result['watchdog_recovery'] = {'before': replacement['pid'], 'after': healthy['pid']}
        result['checks'].append('bounded_watchdog_recovers_hung_fixture_only')

        class Impostor(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                body = b'{"bundle":"wrong","pid":0}'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        impostor = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Impostor)
        thread = threading.Thread(target=impostor.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
        thread.start()
        try:
            specpath = root / 'artifacts/collision.json'
            spec = json.loads(specpath.read_text())
            spec['port'] = impostor.server_port
            atomic(specpath, spec)
            reserve(root, 'bad-candidate', 'collision')
            wait_for('collision fixture was not attempted', lambda: event_count(root, 'bootstrap', 'collision') > 0)
            # A 200 on a port is not readiness of this launchd instance.
            atomic(root / 'collision.ready', {'pid': os.getpid(), 'port': impostor.server_port})
            refused = event_count(root, 'activation-refused', 'collision')
            request_activation(root, 'collision', 3)
            wait_for('bad readiness was accepted', lambda: event_count(root, 'activation-refused', 'collision') > refused)
            assert active(root) == ('v2', 2)
            assert worker_health(root, 'v2')['pid'] == healthy['pid']
            reserve(root, 'bad-candidate', 'collision', seconds=-1)
            wait_for('failed candidate job remained', lambda: not job(root, 'collision')['loaded'])
        finally:
            impostor.shutdown()
            impostor.server_close()
            thread.join(timeout=3)
        result['checks'].append('port_collision_and_impostor_health_do_not_replace_active_version')

        reserve(root, 'rollback-cache', 'v1')
        rollback = wait_for('cached v1 did not prepare', lambda: worker_health(root, 'v1'))
        (root / 'pause-transaction').touch()
        request_activation(root, 'v1', 3)
        wait_for('transaction pause not reached', lambda: (root / 'transaction-open').exists())
        assert active(root) == ('v2', 2), 'uncommitted activation leaked to readers'
        previous = controller_ready(root)['pid']
        launch(root, 'kill', 'controller')
        (root / 'pause-transaction').unlink()
        wait_for('controller did not recover transaction crash', lambda: controller_ready(root, previous))
        assert active(root) == ('v2', 2)
        assert worker_health(root, 'v1')['pid'] == rollback['pid']
        assert worker_health(root, 'v2')['pid'] == healthy['pid']
        request_activation(root, 'v1', 3)
        wait_for('explicit rollback did not commit', lambda: active(root) == ('v1', 3))
        result['checks'].append('SIGKILL_during_SQLite_activation_preserves_committed_state')
        result['checks'].append('explicit_new_generation_rollback_uses_cached_ready_version')

        reserve(root, 'developer', 'dev')
        dev = wait_for('dev fixture did not start', lambda: worker_health(root, 'dev'))
        get_json(dev['port'], '/mark')
        get_json(rollback['port'], '/mark')
        assert (root / 'data/dev/dev/marker').read_text() == dev['bundle']
        assert (root / 'data/prod/v1/marker').read_text() == rollback['bundle']
        reserve(root, 'developer', 'dev', seconds=-1)
        wait_for('dev did not expire', lambda: not job(root, 'dev')['loaded'])
        assert active(root) == ('v1', 3)
        result['checks'].append('development_storage_and_expiry_are_separate')

        previous_workers = {name: worker_health(root, name)['pid'] for name in ('v1', 'v2')}
        launch(root, 'bootout', 'controller')
        for name in ('v1', 'v2'):
            launch(root, 'bootout', name)
        launch(root, 'bootstrap', 'controller')
        wait_for('cached controller recovery failed', lambda: controller_ready(root))
        for name in ('v1', 'v2'):
            restored = wait_for('cached worker recovery failed', lambda name=name: worker_health(root, name))
            assert restored['pid'] != previous_workers[name]
        assert active(root) == ('v1', 3)
        result['checks'].append('full_fixture_unload_and_restore_uses_only_local_journal_and_cache')
        result['passed'] = True
    except Exception as error:
        result.update({'passed': False, 'failure_type': type(error).__name__, 'failure': str(error)[:180]})
        result['fixture_error_types'] = {}
        for name in NAMES:
            logfile = root / (name + '.stderr')
            if logfile.exists():
                with logfile.open('rb') as handle:
                    handle.seek(max(0, logfile.stat().st_size - 4096))
                    errors = re.findall(r'^([A-Za-z]+Error):', handle.read().decode('utf8', errors='replace'), re.M)
                if errors:
                    result['fixture_error_types'][name] = errors
    finally:
        if connection:
            connection.close()
        if (root / 'run.json').exists():
            result['cleanup'] = cleanup(root)
        else:
            result['cleanup'] = {'labels_absent': True, 'remaining_labels': [],
                                  'owned_processes_absent': True, 'remaining_owned_pids': []}
        result['production_after'] = production_snapshot()
        result['production_unchanged'] = before == result['production_after']
        result['seconds'] = round(time.monotonic() - started, 3)
        result['check_count'] = len(result['checks'])
        clean = result['cleanup']['labels_absent'] and result['cleanup']['owned_processes_absent']
        if clean:
            shutil.rmtree(str(root))  # Exclusively this run's generated files.
            result['cleanup']['scratch_removed'] = True
        else:
            result['cleanup']['scratch_retained_at'] = str(root)
        result['passed'] = bool(result.get('passed') and result['production_unchanged'] and
                                clean)
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('smoke', 'controller', 'worker'), default='smoke')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--name', choices=NAMES[1:])
    args = parser.parse_args()
    if args.mode == 'controller':
        sys.exit(controller(args.root))
    elif args.mode == 'worker':
        config(args.root)
        worker(args.root, args.name)
    else:
        sys.exit(run_smoke())
