#!/usr/bin/env python3
"""Live GitHub -> synthetic approval integration. Never dispatches CI or deploys.

--local uses this Mac's configured gh. --carter keeps gh/auth here and forwards
bounded live CI query/results over existing authenticated SSH; no token transfer.
Only ephemeral loopback TLS/launchd fixtures are changed on either machine.
"""
import argparse
import base64
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import github_ci as ci
import launchd_smoke as lab
import release_transport_smoke as transport


def verdict(reader, query):
    try:
        return {'ok': True, 'evidence': reader.verify(query)}
    except ci.CIDenied:
        return {'ok': False, 'kind': 'denied'}
    except ci.CIUnavailable:
        return {'ok': False, 'kind': 'unavailable'}


class BridgeServer:
    def __init__(self, root, callback):
        self.root, self.callback = root, callback
        self.stop_event = threading.Event()
        self.requests, self.successes = 0, 0
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(str(root / 'ci.sock'))
        os.chmod(str(root / 'ci.sock'), 0o600)
        self.listener.listen(2)
        self.listener.settimeout(.2)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.stop_event.is_set():
            try:
                channel, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with channel:
                channel.settimeout(35)
                try:
                    with channel.makefile('rb') as handle:
                        request = ci.line_read(handle)
                    self.requests += 1
                    response = self.callback(request['query'])
                    self.successes += int(bool(response.get('ok')))
                    channel.sendall(json.dumps(dict(response, id=request['id'])).encode() + b'\n')
                except (OSError, ValueError, KeyError, ci.CIUnavailable):
                    pass  # Caller fails closed on EOF/timeouts.

    def close(self):
        self.stop_event.set()
        self.listener.close()
        self.thread.join(timeout=36)
        if self.thread.is_alive():
            raise RuntimeError('live CI bridge did not stop')
        (self.root / 'ci.sock').unlink(missing_ok=True)


def remote_callback(query):
    identifier = uuid.uuid4().hex
    print(json.dumps({'type': 'ci-query', 'id': identifier, 'query': query}), flush=True)
    reply = ci.line_read(sys.stdin.buffer)
    if reply.get('id') != identifier:
        raise ci.CIUnavailable('SSH bridge response mismatch')
    return reply


def integration(target, callback=None, collector=None):
    root = Path(tempfile.mkdtemp(prefix='carter-launchd-smoke-')).resolve()
    root.chmod(0o700)
    before = lab.production_snapshot()
    bridge, all_bridges, pids = None, [], []
    result = {'checks': [], 'target': target, 'production_before': before,
              'python': __import__('platform').python_version(),
              'sources': {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                          for name in ('github_ci.py', 'release_transport_smoke.py', 'launchd_smoke.py',
                                       'github_ci_integration.py')}}
    started = time.monotonic()
    checks = result['checks']
    def request(status, identity, path, value=None, nonce=None):
        port = transport.strict_json((root / 'transport.json').read_bytes())['port']
        connection = http.client.HTTPSConnection('127.0.0.1', port,
                    context=transport.client_context(root, identity), timeout=40)
        try:
            actual, body = transport.call(root, identity, 'GET' if value is None else 'POST', path,
                                          value, nonce=nonce, connection=connection)
            assert actual == status, (actual, body.get('error'))
            return body
        finally:
            connection.close()
    def server_ready(old=None):
        ready = transport.strict_json((root / 'transport.ready').read_bytes())
        info = lab.job_from_output(transport.transport_job(root, 'print'))
        return ready if ready['pid'] == info.get('pid') and ready['pid'] != old else None
    try:
        transport.initialise_transport(root)
        settings = transport.strict_json((root / 'transport.json').read_bytes())
        settings['ci_mode'] = 'github-local' if collector else 'github-bridge'
        if collector:
            settings['ci_socket'] = collector.socket
        lab.atomic(root / 'transport.json', settings)
        bridge = collector.start() if collector else BridgeServer(root, callback)
        if not collector:
            all_bridges.append(bridge)
        transport.transport_job(root, 'bootstrap')
        ready = lab.wait_for('live CI TLS transport not ready', server_ready)
        pids.append(ready['pid'])
        artifact = transport.make_archive()
        query = target['query']
        approval = transport.record('v1', artifact, query['source_sha'], 10,
                                    run_id=query['run_id'], attempt=query['attempt'],
                                    expires_at=int(time.time()) + 240)
        envelope = transport.signed(root, approval, artifact)

        # A passing local fixture lies about a real run. github-bridge ignores it.
        forged_record = dict(approval, run_id=query['run_id'] + 1)
        fake = {query['source_sha']: dict(target['evidence'], run_id=forged_record['run_id'])}
        lab.atomic(root / 'verified-checks.json', fake)
        request(403, 'deployer', '/v1/prepare', transport.signed(root, forged_record, artifact))
        assert not lab.job(root, 'controller')['loaded'] and not lab.job(root, 'v1')['loaded']
        assert not (root / 'cache').exists()
        checks.append('forged_local_CI_file_cannot_admit_code_in_live_provider_mode')
        request(403, 'deployer', '/v1/prepare', transport.signed(root,
                dict(approval, attempt=query['attempt'] + 1), artifact))
        checks.append('real_GitHub_rejects_mismatched_run_attempt')

        accepted = request(200, 'deployer', '/v1/prepare', envelope)
        proof = transport.strict_json((root / 'last-github-proof.json').read_bytes())
        assert proof['evidence']['source'] == 'live-github-actions-api'
        assert proof['evidence']['source_sha'] == query['source_sha']
        assert proof['evidence']['run_id'] == query['run_id']
        assert proof['artifact_sha256'] == transport.digest(artifact)
        assert proof['approval_record_sha'] == transport.digest(transport.encoded(approval))
        result['accepted_proof'] = proof
        checks.append('fresh_real_GitHub_exact_check_is_required_inside_signed_prepare_path')
        pid = lab.worker_health(root, 'v1')['pid']
        assert lab.worker_health(root, 'v1')['bundle'] == accepted['bundle']
        request(200, 'deployer', '/v1/activate', {'bundle': accepted['bundle'], 'generation': 10})
        checks.append('real_validated_signed_admission_starts_and_activates_only_fixed_synthetic_worker')
        with contextlib.closing(transport.db(root)) as connection, connection:
            connection.execute("UPDATE identity SET allowed_bundles=? WHERE role='consumer'",
                               (json.dumps([accepted['bundle']]),))
        lease = request(200, 'consumer', '/v1/reserve', {'bundle': accepted['bundle'], 'seconds': 120})
        route = '/v1/leases/' + lease['lease'] + '/value'
        assert request(200, 'consumer', route)['bundle'] == accepted['bundle']
        checks.append('authenticated_source_pinned_consumer_reads_real_validated_fixture')

        bridge.close()
        bridge = None
        next_record = dict(approval, generation=11, issued_at=int(time.time()) - 1,
                           expires_at=int(time.time()) + 240)
        next_envelope = transport.signed(root, next_record, artifact)
        nonce = uuid.uuid4().hex
        request(503, 'deployer', '/v1/prepare', next_envelope, nonce=nonce)
        with contextlib.closing(transport.db(root)) as connection:
            catalog = connection.execute("SELECT generation FROM catalog WHERE environment='prod'").fetchone()[0]
            cached_status = connection.execute('SELECT status FROM nonce WHERE nonce=?', (nonce,)).fetchone()[0]
        assert catalog == 10 and cached_status is None
        assert lab.worker_health(root, 'v1')['pid'] == pid
        assert request(200, 'consumer', route)['bundle'] == accepted['bundle']
        checks.append('CI_outage_blocks_new_admission_without_fixture_fallback_or_interrupting_existing_service')
        bridge = collector.start() if collector else BridgeServer(root, callback)
        if not collector:
            all_bridges.append(bridge)
        request(200, 'deployer', '/v1/prepare', next_envelope, nonce=nonce)
        assert lab.worker_health(root, 'v1')['pid'] == pid
        calls = bridge.requests
        request(200, 'deployer', '/v1/prepare', next_envelope, nonce=nonce)
        assert bridge.requests == calls
        checks.append('same_request_recovers_after_CI_outage_then_retries_idempotently')

        previous = ready['pid']
        transport.transport_job(root, 'kill')
        ready = lab.wait_for('live transport did not recover', lambda: server_ready(previous))
        pids.append(ready['pid'])
        newer = dict(next_record, generation=12)
        calls = bridge.requests
        request(200, 'deployer', '/v1/prepare', transport.signed(root, newer, artifact))
        assert bridge.requests > calls if collector else bridge.requests == calls + 1
        assert lab.worker_health(root, 'v1')['pid'] == pid
        assert request(200, 'consumer', route)['bundle'] == accepted['bundle']
        checks.append('transport_restart_revalidates_real_GitHub_on_new_admission_and_adopts_running_worker')
        if collector:
            previous_collector = collector.pid()
            collector.crash()
            lab.wait_for('collector did not recover', lambda: collector.pid() and collector.pid() != previous_collector and collector.ready())
            request(200, 'deployer', '/v1/prepare', transport.signed(root, dict(newer, generation=13), artifact))
            assert lab.worker_health(root, 'v1')['pid'] == pid
            assert request(200, 'consumer', route)['bundle'] == accepted['bundle']
            checks.append('machine_collector_SIGKILL_recovers_and_mints_fresh_token_without_laptop')
            result['collector_status'] = collector.status()
        result['passed'] = True
    except Exception as error:
        result.update({'passed': False, 'failure_type': type(error).__name__, 'failure': str(error)[:180]})
    finally:
        if collector:
            collector.start()  # Restore the permanent collector even after a failed smoke.
        elif bridge:
            bridge.close()
        result['bridge_queries'] = sum(item.requests for item in all_bridges)
        result['bridge_successes'] = sum(item.successes for item in all_bridges)
        transport.transport_job(root, 'bootout')
        cleanup = lab.cleanup(root)
        cleanup['transport_label_absent'] = transport.transport_job(root, 'print').returncode != 0
        cleanup['bridge_stopped'] = all(not item.thread.is_alive() for item in all_bridges)
        cleanup['bridge_socket_absent'] = not (root / 'ci.sock').exists()
        left = []
        for pid in pids:
            probe = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True)
            if str(root / 'transport.py') in probe.stdout:
                left.append(pid)
        cleanup['transport_processes_absent'] = not left
        clean = all(cleanup[field] for field in ('labels_absent', 'owned_processes_absent', 'transport_label_absent',
                                                 'transport_processes_absent', 'bridge_stopped', 'bridge_socket_absent'))
        result['production_after'] = lab.production_snapshot()
        result['production_unchanged'] = before == result['production_after']
        result['seconds'], result['check_count'] = round(time.monotonic() - started, 3), len(checks)
        if clean:
            shutil.rmtree(str(root))
            cleanup['scratch_and_test_credentials_removed'] = True
        else:
            cleanup['scratch_retained_at'] = str(root)
        result['cleanup'] = cleanup
        result['passed'] = bool(result.get('passed') and clean and result['production_unchanged'])
    return result


def carter_run(reader, target):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import carter
    names = ('github_ci.py', 'github_ci_integration.py', 'release_transport_smoke.py', 'launchd_smoke.py')
    sources = {name: base64.b64encode(Path(__file__).with_name(name).read_bytes()).decode() for name in names}
    bootstrap = '''import base64,json,os,tempfile
from pathlib import Path
root=Path(tempfile.mkdtemp(prefix="carter-ci-bootstrap-"))
os.chmod(str(root),0o700)
for name,value in SOURCES.items():
 path=root/name;path.write_bytes(base64.b64decode(value));path.chmod(0o600)
print(str(root))
'''.replace('SOURCES', repr(sources))
    staged = subprocess.run(carter.ssh_args(carter.host_config()) + ['python3 -'], input=bootstrap,
                            capture_output=True, text=True, timeout=25)
    if staged.returncode:
        raise RuntimeError('Carter staging failed')
    stage = Path(staged.stdout.strip())
    if not stage.is_absolute() or not stage.name.startswith('carter-ci-bootstrap-'):
        raise RuntimeError('Carter stage identity invalid')
    command = shlex.join(['/usr/bin/python3', '-u', str(stage / 'github_ci_integration.py'), '--mode', 'remote'])
    process = subprocess.Popen(carter.ssh_args(carter.host_config()) + [command],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    process.stdin.write(json.dumps(target) + '\n')
    process.stdin.flush()
    result = None
    for line in process.stdout:
        if len(line) > ci.MAX_MESSAGE:
            raise RuntimeError('remote bridge message exceeded bound')
        message = json.loads(line)
        if message.get('type') == 'ci-query':
            response = verdict(reader, message['query'])
            process.stdin.write(json.dumps(dict(response, id=message['id'])) + '\n')
            process.stdin.flush()
        elif message.get('type') == 'result':
            result = message['result']
        else:
            raise RuntimeError('unexpected remote bridge protocol message')
    code = process.wait(timeout=15)
    process.stdin.close()
    process.stdout.close()
    process.stderr.close()
    if result is None:
        raise RuntimeError('remote bridge returned no structured result')
    result['ssh_exit'] = code
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('local', 'carter', 'remote'), required=True)
    args = parser.parse_args()
    if args.mode == 'remote':
        target = ci.line_read(sys.stdin.buffer)
        report = integration(target, remote_callback)
        staging = Path(__file__).resolve().parent
        if staging.name.startswith('carter-ci-bootstrap-'):
            shutil.rmtree(str(staging))  # Only this invocation's source staging files.
        print(json.dumps({'type': 'result', 'result': report}), flush=True)
    else:
        reader = ci.GitHubActions()
        target = reader.select()
        report = integration(target, lambda query: verdict(reader, query)) if args.mode == 'local' else carter_run(reader, target)
        report['read_only_GitHub_API_calls'] = reader.calls
        print(json.dumps(report), flush=True)
    sys.exit(0 if report['passed'] else 1)
