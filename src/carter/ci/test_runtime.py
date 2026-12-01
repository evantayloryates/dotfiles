import datetime
from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import MachineAuth, PERMISSIONS, github_ci


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.clock = [1000.0]
        self.number = 0
        self.app = {'id': 7, 'slug': 'fixture', 'owner': {'login': 'evantayloryates'}, 'permissions': dict(PERMISSIONS)}
        self.install = {'app_id': 7, 'account': {'login': 'evantayloryates'},
                        'repository_selection': 'selected', 'permissions': dict(PERMISSIONS)}
        self.granted = dict(PERMISSIONS)
        self.repos = [{'id': github_ci.REPOSITORY_ID}]
        self.offline = False
        self.requested = None
        def request(method, path, auth, data=None, timeout=8):
            if self.offline:
                raise github_ci.CIUnavailable('fixture_offline')
            if path == '/app':return self.app
            if path == '/app/installations/8':return self.install
            if path == '/app/installations/8/access_tokens':
                self.number += 1
                self.requested = data
                expiry = datetime.datetime.fromtimestamp(self.clock[0]+3600, datetime.timezone.utc).isoformat()
                return {'token': 'synthetic-opaque-' + str(self.number), 'expires_at': expiry,
                        'permissions': self.granted, 'repositories': self.repos}
            return {'ok': True}
        self.auth = MachineAuth({'app_id': 7, 'slug': 'fixture', 'installation_id': 8},
                                request=request, clock=lambda:self.clock[0], signer=lambda:'fixture-jwt')

    def test_mint_is_repository_and_permission_restricted(self):
        self.auth.access_token()
        self.assertEqual(self.requested, {'repository_ids':[github_ci.REPOSITORY_ID], 'permissions':PERMISSIONS})

    def test_valid_token_is_reused_only_in_memory(self):
        self.assertEqual(self.auth.access_token(), self.auth.access_token())
        self.assertEqual(self.auth.minted, 1)

    def test_near_expiry_refreshes_without_user_session(self):
        original = self.auth.access_token()
        self.clock[0] += 3500
        self.assertNotEqual(self.auth.access_token(), original)
        self.assertEqual(self.auth.minted, 2)

    def test_explicit_rotation_mints_distinct_token(self):
        original = self.auth.access_token()
        self.assertNotEqual(self.auth.access_token(force=True), original)

    def test_broader_app_permissions_are_refused(self):
        self.app['permissions']['actions'] = 'write'
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_wrong_owner_is_refused(self):
        self.install['account']['login'] = 'another-owner'
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_all_repository_install_is_refused(self):
        self.install['repository_selection'] = 'all'
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_broader_token_permissions_are_refused(self):
        self.granted['contents'] = 'write'
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_broader_token_repositories_are_refused(self):
        self.repos.append({'id': 999})
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_expired_cache_is_not_fallback_during_outage(self):
        self.auth.access_token()
        self.clock[0] += 3700
        self.offline = True
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()

    def test_other_repository_prefix_is_refused(self):
        with self.assertRaises(github_ci.CIUnavailable):self.auth.get('repos/' + github_ci.REPOSITORY + '-other', 99999)
        self.assertEqual(self.number, 0)

    def test_deadline_expired_before_auth_does_not_mint(self):
        with self.assertRaises(github_ci.CIUnavailable):
            self.auth.get('repos/' + github_ci.REPOSITORY, time.monotonic()-1)
        self.assertEqual(self.number, 0)

    def test_malformed_token_scope_is_refused(self):
        self.repos = [None]
        with self.assertRaises(github_ci.CIUnavailable):self.auth.access_token()


if __name__ == '__main__':unittest.main(verbosity=2)
