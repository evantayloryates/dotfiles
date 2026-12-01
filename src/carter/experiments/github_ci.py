"""Read-only exact-revision GitHub Actions validation and private IPC adapter.

No token export, credential enrollment, Actions dispatch/retry, or deployments.
The IPC endpoint must be provisioned by the trusted synthetic orchestrator.
"""
import json
import re
import shutil
import socket
import subprocess
import time
import uuid

REPOSITORY = 'evantayloryates/yates.live'
REPOSITORY_ID = 1476094474
WORKFLOW_ID = 434162115
WORKFLOW = '.github/workflows/ci.yml'
MAX_MESSAGE = 16384


class CIDenied(Exception):
    pass


class CIUnavailable(Exception):
    pass


def demand(condition, message):
    if not condition:
        raise CIDenied(message)


class GitHubActions:
    def __init__(self, api=None):
        self.api = api or self._gh
        self.calls = 0
        self.gh = shutil.which('gh')

    def _gh(self, path, deadline):
        if not self.gh:
            raise CIUnavailable('github_cli_unavailable')
        timeout = min(8, deadline - time.monotonic())
        if timeout <= 0:
            raise CIUnavailable('github_deadline')
        # Explicit method and host. No token/stdout/stderr is exported to callers.
        try:
            result = subprocess.run([self.gh, 'api', '--hostname', 'github.com', '--method', 'GET', path],
                                    capture_output=True, text=True, timeout=timeout)
            if result.returncode:
                raise CIUnavailable('github_read_failed')
            return json.loads(result.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise CIUnavailable('github_read_unavailable') from error

    def get(self, suffix, deadline):
        self.calls += 1
        try:
            return self.api('repos/' + REPOSITORY + ('/' + suffix if suffix else ''), deadline)
        except (CIDenied, CIUnavailable):
            raise
        except Exception as error:
            raise CIUnavailable('malformed_provider_response') from error

    def run_list(self, sha, deadline):
        result = []
        for page in range(1, 11):
            data = self.get('actions/workflows/%d/runs?head_sha=%s&event=push&per_page=100&page=%d' %
                            (WORKFLOW_ID, sha, page), deadline)
            if not isinstance(data, dict) or not isinstance(data.get('workflow_runs'), list):
                raise CIUnavailable('malformed_run_listing')
            total = data.get('total_count')
            if type(total) is not int or not 0 <= total <= 1000:
                raise CIUnavailable('unbounded_run_listing')
            result.extend(data['workflow_runs'])
            if len(result) >= total:
                return result
            if not data['workflow_runs']:
                raise CIUnavailable('incomplete_run_listing')
        raise CIUnavailable('run_pagination_limit')

    def verify(self, query):
        demand(type(query) is dict and set(query) == {'source_sha', 'run_id', 'attempt'}, 'query_fields')
        sha = query['source_sha']
        demand(isinstance(sha, str) and re.fullmatch(r'[a-f0-9]{40}', sha) and
               type(query['run_id']) is int and query['run_id'] > 0 and
               type(query['attempt']) is int and query['attempt'] > 0, 'query_identity')
        deadline = time.monotonic() + 25
        try:
            metadata = self.get('', deadline)
            demand(metadata['id'] == REPOSITORY_ID and metadata['full_name'] == REPOSITORY, 'repository_identity')
            workflow = self.get('actions/workflows/%d' % WORKFLOW_ID, deadline)
            demand(workflow['id'] == WORKFLOW_ID and workflow['path'] == WORKFLOW and
                   workflow['state'] == 'active', 'workflow_identity')
            candidates = [run for run in self.run_list(sha, deadline) if
                          run['workflow_id'] == WORKFLOW_ID and run['head_sha'] == sha and
                          run['event'] == 'push' and run['head_branch'] == 'master' and
                          run['head_repository']['id'] == REPOSITORY_ID]
            demand(candidates, 'no_eligible_trunk_run')
            latest = max(candidates, key=lambda run: (run['run_number'], run['run_attempt']))
            demand(latest['id'] == query['run_id'], 'superseded_workflow_run')
            before = self.get('actions/runs/%d' % query['run_id'], deadline)
            self.validate_run(before, query)
            # Check the commit is still on master; compare immutable object IDs.
            head = self.get('git/ref/heads/master', deadline)['object']['sha']
            demand(re.fullmatch(r'[a-f0-9]{40}', head), 'master_head_invalid')
            if head != sha:
                relation = self.get('compare/%s...%s' % (sha, head), deadline)
                demand(relation['status'] in ('ahead', 'identical') and
                       relation['merge_base_commit']['sha'] == sha, 'source_not_on_master')
            jobs = []
            for page in range(1, 11):
                data = self.get('actions/runs/%d/attempts/%d/jobs?per_page=100&page=%d' %
                                (query['run_id'], query['attempt'], page), deadline)
                if not isinstance(data.get('jobs'), list) or type(data.get('total_count')) is not int:
                    raise CIUnavailable('malformed_job_listing')
                if not 0 <= data['total_count'] <= 1000:
                    raise CIUnavailable('unbounded_job_listing')
                jobs.extend(data['jobs'])
                if len(jobs) >= data['total_count']:
                    break
                if not data['jobs']:
                    raise CIUnavailable('incomplete_job_listing')
            else:
                raise CIUnavailable('job_pagination_limit')
            required = [job for job in jobs if job['name'] == 'required']
            demand(len(required) == 1, 'required_job_missing_or_ambiguous')
            job = required[0]
            demand(job['run_id'] == query['run_id'] and job['head_sha'] == sha and
                   job['status'] == 'completed' and job['conclusion'] == 'success', 'required_job_not_success')
            after = self.get('actions/runs/%d' % query['run_id'], deadline)
            self.validate_run(after, query)
            demand((before['run_attempt'], before['updated_at']) ==
                   (after['run_attempt'], after['updated_at']), 'run_changed_during_validation')
            final_runs = [run for run in self.run_list(sha, deadline) if
                          run['workflow_id'] == WORKFLOW_ID and run['head_sha'] == sha and
                          run['event'] == 'push' and run['head_branch'] == 'master' and
                          run['head_repository']['id'] == REPOSITORY_ID]
            demand(final_runs, 'trunk_run_disappeared')
            final = max(final_runs, key=lambda run: (run['run_number'], run['run_attempt']))
            demand((final['id'], final['run_attempt']) == (query['run_id'], query['attempt']),
                   'new_run_during_validation')
            return {'repository': REPOSITORY, 'repository_id': REPOSITORY_ID,
                    'ref': 'refs/heads/master', 'source_sha': sha, 'workflow': WORKFLOW,
                    'workflow_id': WORKFLOW_ID, 'check': 'required', 'required_job_id': job['id'],
                    'status': 'completed', 'conclusion': 'success', 'run_id': query['run_id'],
                    'latest_attempt': query['attempt'], 'verified_at': time.time(),
                    'source': 'live-github-actions-api', 'master_head_observed': head}
        except (KeyError, TypeError, ValueError) as error:
            raise CIUnavailable('malformed_github_metadata') from error

    @staticmethod
    def validate_run(run, query):
        demand(run['id'] == query['run_id'] and run['head_sha'] == query['source_sha'] and
               run['workflow_id'] == WORKFLOW_ID and run['path'] == WORKFLOW and
               run['head_repository']['id'] == REPOSITORY_ID and run['event'] == 'push' and
               run['head_branch'] == 'master' and run['run_attempt'] == query['attempt'] and
               run['status'] == 'completed' and run['conclusion'] == 'success', 'run_not_exact_success')

    def select(self):
        """Select a currently passing trunk revision without creating/rerunning CI."""
        deadline = time.monotonic() + 25
        head = self.get('git/ref/heads/master', deadline)['object']['sha']
        candidates = self.run_list(head, deadline)
        candidates.sort(key=lambda run: (run['run_number'], run['run_attempt']), reverse=True)
        for candidate in candidates[:1]:
            query = {key: candidate[value] for key, value in
                     (('source_sha', 'head_sha'), ('run_id', 'id'), ('attempt', 'run_attempt'))}
            try:
                proof = self.verify(query)
                return {'query': query, 'evidence': proof, 'selected_current_head': True}
            except CIDenied:
                pass
        # A pending/failed head does not authorize falling back to an older attempt
        # on that same commit. An older passing master revision is explicit.
        historical = self.get('actions/workflows/%d/runs?branch=master&event=push&per_page=10' % WORKFLOW_ID,
                              time.monotonic() + 20)['workflow_runs']
        for candidate in historical:
            if candidate['head_sha'] == head or candidate['status'] != 'completed' or candidate['conclusion'] != 'success':
                continue
            query = {'source_sha': candidate['head_sha'], 'run_id': candidate['id'], 'attempt': candidate['run_attempt']}
            try:
                return {'query': query, 'evidence': self.verify(query), 'selected_current_head': False}
            except CIDenied:
                continue
        raise CIUnavailable('no_passing_trunk_revision_available')


def line_read(handle):
    raw = handle.readline(MAX_MESSAGE + 1)
    if not raw or len(raw) > MAX_MESSAGE or not raw.endswith(b'\n'):
        raise CIUnavailable('bridge_message_invalid')
    try:
        return json.loads(raw)
    except ValueError as error:
        raise CIUnavailable('bridge_message_invalid') from error


def bridge_query(root, query, socket_path=None):
    """Server-owned socket, never a client-selected URL or supplied evidence file."""
    identifier = uuid.uuid4().hex
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.settimeout(30)
        try:
            channel.connect(str(socket_path or root / 'ci.sock'))
            channel.sendall(json.dumps({'id': identifier, 'query': query}).encode() + b'\n')
            with channel.makefile('rb') as handle:
                reply = line_read(handle)
        except OSError as error:
            raise CIUnavailable('github_bridge_unavailable') from error
    if reply.get('id') != identifier:
        raise CIUnavailable('github_bridge_identity')
    if not reply.get('ok'):
        if reply.get('kind') == 'denied':
            raise CIDenied('github_exact_check_denied')
        raise CIUnavailable('github_bridge_unavailable')
    evidence = reply.get('evidence')
    stamp = evidence.get('verified_at') if isinstance(evidence, dict) else None
    if not isinstance(evidence, dict) or evidence.get('source') != 'live-github-actions-api' or \
            type(stamp) not in (int, float) or not 0 <= time.time() - stamp <= 10:
        raise CIUnavailable('github_bridge_stale_or_malformed')
    return evidence


def local_query(socket_path, query):
    """Trusted controller configuration only; private same-user local socket."""
    import os
    from pathlib import Path
    import stat
    if not isinstance(socket_path, (str, Path)):
        raise CIUnavailable('collector_socket_policy')
    path = Path(socket_path)
    if not path.is_absolute() or path.is_symlink() or path.parent.is_symlink():
        raise CIUnavailable('collector_socket_policy')
    try:
        parent, node = path.parent.stat(), path.stat()
        if (parent.st_uid != os.getuid() or parent.st_mode & 0o077 or
                node.st_uid != os.getuid() or node.st_mode & 0o077 or not stat.S_ISSOCK(node.st_mode)):
            raise CIUnavailable('collector_socket_policy')
    except OSError as error:
        raise CIUnavailable('local_collector_unavailable') from error
    return bridge_query(path.parent, query, socket_path=path)
