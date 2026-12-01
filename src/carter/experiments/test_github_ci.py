"""Adversarial provider-contract tests. No network, GitHub writes or launchd."""
import copy
import json
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
import os

from github_ci import (GitHubActions, REPOSITORY, REPOSITORY_ID, WORKFLOW, WORKFLOW_ID,
                       CIDenied, CIUnavailable, bridge_query)

SHA = 'a' * 40
QUERY = {'source_sha': SHA, 'run_id': 10, 'attempt': 1}


class Provider:
    def __init__(self):
        self.repo = {'id': REPOSITORY_ID, 'full_name': REPOSITORY}
        self.workflow = {'id': WORKFLOW_ID, 'path': WORKFLOW, 'state': 'active'}
        self.run = {'id': 10, 'workflow_id': WORKFLOW_ID, 'head_sha': SHA,
                    'event': 'push', 'head_branch': 'master', 'head_repository': {'id': REPOSITORY_ID},
                    'run_number': 20, 'run_attempt': 1, 'path': WORKFLOW,
                    'status': 'completed', 'conclusion': 'success', 'updated_at': 'fixed'}
        self.listed = None
        self.jobs = [{'id': 20, 'name': 'required', 'run_id': 10, 'head_sha': SHA,
                      'status': 'completed', 'conclusion': 'success'}]
        self.head = SHA
        self.comparison = {'status': 'ahead', 'merge_base_commit': {'sha': SHA}}
        self.run_reads = 0
        self.race = False
        self.new_run_race = False
        self.list_reads = 0
        self.pagination = None
        self.calls = []

    def __call__(self, path, deadline):
        self.calls.append(path)
        base = 'repos/' + REPOSITORY
        if path == base:
            value = self.repo
        elif path == base + '/actions/workflows/' + str(WORKFLOW_ID):
            value = self.workflow
        elif '/runs?head_sha=' in path:
            self.list_reads += 1
            value = {'workflow_runs': self.listed if self.listed is not None else [self.run], 'total_count': 1}
            if self.new_run_race and self.list_reads > 1:
                value = {'workflow_runs': [dict(self.run, id=11, run_number=21)], 'total_count': 1}
        elif path == base + '/actions/runs/10':
            self.run_reads += 1
            value = dict(self.run)
            if self.race and self.run_reads > 1:
                value['updated_at'] = 'changed'
        elif path == base + '/git/ref/heads/master':
            value = {'object': {'sha': self.head}}
        elif '/compare/' in path:
            value = self.comparison
        elif '/attempts/1/jobs?' in path:
            if self.pagination:
                page = int(path.rsplit('page=', 1)[1])
                value = self.pagination[page]
            else:
                value = {'jobs': self.jobs, 'total_count': len(self.jobs)}
        else:
            raise AssertionError('unexpected API path')
        return copy.deepcopy(value)


class Contract(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()

    def verify(self, query=None):
        return GitHubActions(self.provider).verify(query or QUERY)

    def denied(self):
        with self.assertRaises(CIDenied):
            self.verify()

    def test_exact_success(self):
        value = self.verify()
        self.assertEqual(value['required_job_id'], 20)
        self.assertEqual(value['source'], 'live-github-actions-api')
        self.assertEqual(self.provider.run_reads, 2)

    def test_repository_id_is_pinned(self):
        self.provider.repo['id'] += 1
        self.denied()

    def test_workflow_id_and_path_are_pinned(self):
        self.provider.workflow['path'] = '.github/workflows/untrusted.yml'
        self.denied()

    def test_disabled_workflow_is_not_accepted(self):
        self.provider.workflow['state'] = 'disabled_manually'
        self.denied()

    def test_fork_run_is_not_trunk_evidence(self):
        self.provider.run['head_repository']['id'] += 1
        self.denied()

    def test_pull_request_run_is_not_trunk_evidence(self):
        self.provider.run['event'] = 'pull_request'
        self.denied()

    def test_other_branch_is_not_trunk_evidence(self):
        self.provider.run['head_branch'] = 'feature'
        self.denied()

    def test_old_run_cannot_hide_newer_failed_run(self):
        later = dict(self.provider.run, id=11, run_number=21, conclusion='failure')
        self.provider.listed = [self.provider.run, later]
        self.denied()

    def test_old_attempt_cannot_hide_newer_attempt(self):
        self.provider.run['run_attempt'] = 2
        self.denied()

    def test_queued_run_is_not_eligible(self):
        self.provider.run.update(status='queued', conclusion=None)
        self.denied()

    def test_cancelled_run_is_not_success(self):
        self.provider.run['conclusion'] = 'cancelled'
        self.denied()

    def test_skipped_required_job_is_not_success(self):
        self.provider.jobs[0]['conclusion'] = 'skipped'
        self.denied()

    def test_wrong_job_revision_is_denied(self):
        self.provider.jobs[0]['head_sha'] = 'b' * 40
        self.denied()

    def test_missing_required_job_is_denied(self):
        self.provider.jobs[0]['name'] = 'unrelated'
        self.denied()

    def test_duplicate_required_job_is_denied(self):
        self.provider.jobs.append(dict(self.provider.jobs[0], id=21))
        self.denied()

    def test_rerun_race_is_denied(self):
        self.provider.race = True
        self.denied()

    def test_new_push_run_during_validation_is_denied(self):
        self.provider.new_run_race = True
        self.denied()

    def test_historical_revision_must_still_be_on_master(self):
        self.provider.head = 'b' * 40
        self.assertEqual(self.verify()['source_sha'], SHA)

    def test_diverged_revision_is_denied(self):
        self.provider.head = 'b' * 40
        self.provider.comparison = {'status': 'diverged', 'merge_base_commit': {'sha': 'c' * 40}}
        self.denied()

    def test_required_job_can_be_on_later_page(self):
        self.provider.pagination = {1: {'total_count': 2, 'jobs': [dict(self.provider.jobs[0], name='other')]},
                                    2: {'total_count': 2, 'jobs': self.provider.jobs}}
        self.assertEqual(self.verify()['required_job_id'], 20)

    def test_partial_job_listing_never_proves_success(self):
        self.provider.pagination = {1: {'total_count': 2, 'jobs': self.provider.jobs},
                                    2: {'total_count': 2, 'jobs': []}}
        with self.assertRaises(CIUnavailable):
            self.verify()

    def test_unknown_provider_shape_fails_closed(self):
        del self.provider.run['updated_at']
        with self.assertRaises(CIUnavailable):
            self.verify()

    def test_provider_outage_fails_closed(self):
        def offline(*args):
            raise CIUnavailable('offline')
        with self.assertRaises(CIUnavailable):
            GitHubActions(offline).verify(QUERY)

    def test_untrusted_query_cannot_choose_API_path(self):
        with self.assertRaises(CIDenied):
            self.verify(dict(QUERY, source_sha='../secrets'))
        self.assertEqual(self.provider.calls, [])

    def test_boolean_is_not_a_run_identifier(self):
        with self.assertRaises(CIDenied):
            self.verify(dict(QUERY, run_id=True))
        self.assertEqual(self.provider.calls, [])


class Bridge(unittest.TestCase):
    def query(self, reply, local=False):
        with tempfile.TemporaryDirectory(prefix='ci-bridge-test-') as directory:
            root = Path(directory)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(str(root / 'ci.sock'))
                os.chmod(str(root / 'ci.sock'), 0o600)
                listener.listen(1)
                def serve():
                    connection, _ = listener.accept()
                    with connection, connection.makefile('rb') as handle:
                        request = json.loads(handle.readline())
                        response = reply(request)
                        connection.sendall(json.dumps(response).encode() + b'\n')
                worker = threading.Thread(target=serve, daemon=True)
                worker.start()
                try:
                    return __import__('github_ci').local_query(root / 'ci.sock', QUERY) if local else bridge_query(root, QUERY)
                finally:
                    worker.join(timeout=2)

    def test_private_local_collector_socket_accepts_fresh_evidence(self):
        proof = self.query(lambda q: {'id':q['id'],'ok':True,'evidence':
            {'source':'live-github-actions-api','verified_at':time.time()}}, local=True)
        self.assertEqual(proof['source'], 'live-github-actions-api')

    def test_local_collector_missing_has_no_fixture_fallback(self):
        from github_ci import local_query
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(CIUnavailable):
            local_query(Path(directory)/'ci.sock', QUERY)

    def test_local_collector_insecure_parent_is_refused(self):
        from github_ci import local_query
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(str(root/'ci.sock'))
                os.chmod(root, 0o755)
                with self.assertRaises(CIUnavailable):local_query(root/'ci.sock', QUERY)

    def test_local_collector_regular_file_is_refused(self):
        from github_ci import local_query
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'ci.sock';path.write_text('untrusted fixture');path.chmod(0o600)
            with self.assertRaises(CIUnavailable):local_query(path, QUERY)

    def test_old_bridge_evidence_is_not_reused(self):
        with self.assertRaises(CIUnavailable):
            self.query(lambda q: {'id': q['id'], 'ok': True, 'evidence':
                                 {'source': 'live-github-actions-api', 'verified_at': time.time() - 20}})

    def test_bridge_reply_cannot_cross_requests(self):
        with self.assertRaises(CIUnavailable):
            self.query(lambda q: {'id': 'wrong', 'ok': True})

    def test_fixture_reply_is_not_live_proof(self):
        with self.assertRaises(CIUnavailable):
            self.query(lambda q: {'id': q['id'], 'ok': True, 'evidence':
                                 {'source': 'fixture', 'verified_at': time.time()}})

    def test_malformed_bridge_time_fails_closed(self):
        with self.assertRaises(CIUnavailable):
            self.query(lambda q: {'id': q['id'], 'ok': True, 'evidence':
                                 {'source': 'live-github-actions-api', 'verified_at': 'not a time'}})

    def test_missing_bridge_has_no_file_fallback(self):
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(CIUnavailable):
            bridge_query(Path(directory), QUERY)


if __name__ == '__main__':
    unittest.main(verbosity=2)
