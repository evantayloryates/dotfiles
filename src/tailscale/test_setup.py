import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('tailscale_setup', Path(__file__).with_name('setup.py'))
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
REAL_STATUS = setup.status


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.running = {'BackendState': 'Running', 'CurrentTailnet': {'MagicDNSSuffix': 'taile8fdd0.ts.net'},
                        'Self': {'DNSName': 'carter.taile8fdd0.ts.net.', 'TailscaleIPs': ['100.1.2.3'], 'Online': True}}
        for name, replacement in [('runtime', ('/fake/tailscale', 'daemon')),
                                  ('status', self.running)]:
            mock = patch.object(setup, name, return_value=replacement)
            mock.start()
            self.addCleanup(mock.stop)
        for name, replacement in [('system', 'Darwin')]:
            mock = patch.object(setup.platform, name, return_value=replacement)
            mock.start()
            self.addCleanup(mock.stop)
        mock = patch.object(setup.os, 'geteuid', return_value=501)
        mock.start()
        self.addCleanup(mock.stop)

    def test_running_is_idempotent_and_never_reads_an_enrollment_key(self):
        with patch.object(setup, 'broker_key') as key, patch.object(setup, 'install_app') as install, \
             patch.object(setup, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            setup.provision()
            setup.provision()
        key.assert_not_called()
        install.assert_not_called()
        self.assertTrue(all(call.args[0][1] == 'set' for call in run.call_args_list))

    def test_different_tailnet_is_not_logged_out_or_reauthenticated(self):
        with patch.object(setup, 'status', return_value=dict(self.running, CurrentTailnet={'MagicDNSSuffix':'other.ts.net'})), \
             patch.object(setup, 'broker_key') as key, patch.object(setup, 'run') as run:
            with self.assertRaisesRegex(setup.SetupError, 'different tailnet'):
                setup.provision()
        key.assert_not_called()
        run.assert_not_called()

    def test_auth_key_goes_to_stdin_only_and_login_failure_never_echoes_it(self):
        secret = 'tskey-auth-SYNTHETIC-TEST'
        with patch.object(setup, 'status', return_value={'BackendState':'NeedsLogin'}), \
             patch.object(setup, 'broker_key', return_value=secret), \
             patch.object(setup, 'run', return_value=subprocess.CompletedProcess([], 1, secret, secret)) as run:
            with self.assertRaises(setup.SetupError) as error:
                setup.provision()
        self.assertNotIn(secret, str(error.exception))
        call = run.call_args
        self.assertNotIn(secret, str(call.args[0]))
        self.assertNotIn(secret, str(call.kwargs['env']))
        self.assertEqual(call.kwargs['input'], secret + '\n')
        self.assertIn('--auth-key=file:/dev/stdin', call.args[0])

    def test_backend_approval_wait_does_not_fetch_credentials(self):
        with patch.object(setup, 'status', side_effect=setup.SetupError('approval required')), \
             patch.object(setup, 'broker_key') as key:
            with self.assertRaises(setup.SetupError):
                setup.provision()
        key.assert_not_called()

    def test_status_timeout_gives_macOS_onboarding_instruction(self):
        with patch.object(setup.subprocess, 'run', side_effect=subprocess.TimeoutExpired('tailscale', 15)):
            with self.assertRaisesRegex(setup.SetupError, 'Network Extension/VPN'):
                REAL_STATUS('/fake/tailscale')

    def test_pending_system_extension_names_the_exact_approval_page(self):
        pending = '\t* W5364U7YZB io.tailscale.ipn.macsys.network-extension (1.104.7) Tailscale [activated waiting for user]'
        with patch.object(setup.subprocess, 'run', side_effect=[
                subprocess.TimeoutExpired('tailscale',15),
                subprocess.CompletedProcess([],0,pending,'')]):
            with self.assertRaisesRegex(setup.SetupError, 'Login Items & Extensions > Network Extensions') as error:
                REAL_STATUS('/fake/tailscale')
        self.assertIn('VPN settings toggle is a separate step', str(error.exception))

    def test_stopped_login_resumes_without_auth_key(self):
        with patch.object(setup, 'status', side_effect=[dict(self.running, BackendState='Stopped'),self.running,self.running]), \
             patch.object(setup, 'broker_key') as key, \
             patch.object(setup, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            setup.provision()
        key.assert_not_called()
        self.assertEqual(run.call_args_list[0].args[0], ['/fake/tailscale','up','--timeout=30s'])

    def test_check_is_read_only(self):
        with patch.object(setup, 'run') as run, patch.object(setup, 'broker_key') as key, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(setup.provision(check_only=True), 0)
        run.assert_not_called()
        key.assert_not_called()

    def test_login_agent_is_idempotent_and_preserves_custom_user_work(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(setup.Path, 'home', return_value=Path(temporary)), \
             patch.object(setup, 'run', return_value=subprocess.CompletedProcess([],0,'','')), \
             patch.object(setup, 'checked') as bootstrap:
            setup.ensure_login_agent()
            path = Path(temporary) / 'Library/LaunchAgents' / (setup.LOGIN_LABEL + '.plist')
            original = path.read_bytes()
            stamp = path.stat().st_mtime_ns
            setup.ensure_login_agent()
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(path.stat().st_mtime_ns, stamp)
            bootstrap.assert_not_called()
            path.write_text('custom user-owned file')
            with self.assertRaisesRegex(setup.SetupError, 'left untouched'):
                setup.ensure_login_agent()
            self.assertEqual(path.read_text(), 'custom user-owned file')

    def test_broker_failure_fails_closed_without_raw_stderr(self):
        with patch.object(setup.Path, 'is_file', return_value=True), \
             patch.object(setup, 'run', return_value=subprocess.CompletedProcess([],125,'','SENSITIVE STDERR')):
            with self.assertRaisesRegex(setup.SetupError, '125') as error:
                setup.broker_key({'auth_key_ref':'op://vault/item/credential', 'op_account':'account-id'})
        self.assertNotIn('SENSITIVE', str(error.exception))


if __name__ == '__main__':
    unittest.main()
