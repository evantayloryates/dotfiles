"""Safety and convergence tests. Every system command is blocked by default."""
import importlib.util
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('server_mode', Path(__file__).with_name('server_mode.py'))
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class ServerModeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.state = self.home / 'state'
        for context in (patch.object(server, 'STATE', self.state),
                        patch.object(server.Path, 'home', return_value=self.home),
                        patch.object(server, 'run', side_effect=AssertionError('unexpected system command'))):
            context.start()
            self.addCleanup(context.stop)

    def test_identity_guard_precedes_all_mutation(self):
        with patch.object(server, 'require_carter', side_effect=RuntimeError('wrong host')), \
             patch.object(server, 'apply') as apply:
            with self.assertRaises(RuntimeError):
                server.main(['apply'])
            apply.assert_not_called()

    def test_profile_is_stable_and_restricts_only_intended_capabilities(self):
        a = server.configuration_profile(['com.apple.Notes', server.PROBE_ID])
        b = server.configuration_profile([server.PROBE_ID, 'com.apple.Notes'])
        self.assertEqual(a, b)
        self.assertFalse(a['PayloadRemovalDisallowed'])
        notifications, restrictions = a['PayloadContent']
        self.assertTrue(all(not item['NotificationsEnabled'] for item in notifications['NotificationSettings']))
        for key in ('allowScreenShot', 'allowRemoteScreenObservation', 'allowAssistant'):
            self.assertNotIn(key, restrictions)
        self.assertNotIn('spotlight', plistlib.dumps(a).decode().lower())

    def test_profile_repeat_preserves_file(self):
        with patch.object(server, 'application_ids', return_value=['com.apple.Notes']):
            path, digest, changed = server.generate_profile()
            before = path.stat().st_mtime_ns
            self.assertTrue(changed)
            again, second_digest, changed = server.generate_profile()
            self.assertFalse(changed)
            self.assertEqual((again, second_digest, path.stat().st_mtime_ns), (path, digest, before))

    def test_stale_profile_is_not_current(self):
        fixture = server.configuration_profile(['old.app'])
        server.run.side_effect = None
        server.run.return_value = subprocess.CompletedProcess([], 0, plistlib.dumps(fixture).decode())
        with patch.object(server, 'application_ids', return_value=['new.app']):
            status = server.profile_status()
        self.assertTrue(status['installed'])
        self.assertFalse(status['current'])
        self.assertEqual(status['missing_notification_ids'], ['new.app'])

    def test_system_profile_report_is_decoded_only_for_our_profile(self):
        expected = server.configuration_profile(['fixture.app'])
        fixture = {'spconfigprofile_profile_identifier': server.PROFILE_ID,
            '_items': [{'spconfigprofile_payload_identifier': payload['PayloadIdentifier'],
                        'spconfigprofile_payload_data': plistlib.dumps(payload).decode()}
                       for payload in expected['PayloadContent']]}
        calls = []
        def command(args, check=False, **kwargs):
            calls.append(args)
            if args[0].endswith('profiles'):
                text = plistlib.dumps({}).decode()
            elif args[0].endswith('system_profiler'):
                text = plistlib.dumps([fixture]).decode()
            else:
                text = kwargs['input']
            return subprocess.CompletedProcess(args, 0, text)
        server.run.side_effect = command
        with patch.object(server, 'application_ids', return_value=['fixture.app']):
            self.assertTrue(server.profile_status()['current'])

    def test_system_report_scalar_strings_are_normalized_without_accepting_enabled_notifications(self):
        expected = server.configuration_profile(['fixture.app'])
        notifications = expected['PayloadContent'][0]['NotificationSettings'][0]
        for key in list(notifications):
            if key != 'BundleIdentifier':
                notifications[key] = '0'
        restrictions = expected['PayloadContent'][1]
        for key in restrictions:
            if key.startswith('allow'):
                restrictions[key] = '0'
        server.run.side_effect = None
        server.run.return_value = subprocess.CompletedProcess([], 0, plistlib.dumps(expected).decode())
        with patch.object(server, 'application_ids', return_value=['fixture.app']):
            self.assertTrue(server.profile_status()['current'])
            notifications['NotificationsEnabled'] = '1'
            server.run.return_value = subprocess.CompletedProcess([], 0, plistlib.dumps(expected).decode())
            self.assertFalse(server.profile_status()['current'])

    def test_job_state_does_not_read_nested_coalition_state_or_environment(self):
        server.run.side_effect = None
        server.run.return_value = subprocess.CompletedProcess([], 0,
            'job = {\n\tstate = running\n\tpid = 123\n\tenvironment = {\n\t\tSECRET = hidden\n\t}\n\tcoalition = {\n\t\tstate = active\n\t}\n}')
        result = server.job_status('fixture')
        self.assertEqual(result, {'loaded': True, 'state': 'running', 'pid': '123'})

    def test_apply_keeps_first_baseline_and_defers_active_recording(self):
        label = 'com.taylor.smart-record'
        directory = self.home / 'Library/LaunchAgents'
        directory.mkdir(parents=True)
        (directory / (label + '.plist')).write_bytes(plistlib.dumps({'Label': label}))
        values = {'domain': {}}
        disabled = {}
        calls = []
        def command(args, check=False):
            calls.append(args)
            if args[1] == 'disable':
                disabled[label] = True
            return subprocess.CompletedProcess(args, 0, '')
        server.run.side_effect = command
        def write(domain, key, value):
            values[domain][key] = value
        with patch.object(server, 'PREFERENCES', {'domain': {'key': False}}), \
             patch.object(server, 'OPTIONAL', (label,)), \
             patch.object(server, 'domain_values', side_effect=lambda domain: dict(values[domain])), \
             patch.object(server, 'write_preference', side_effect=write), \
             patch.object(server, 'disabled_jobs', side_effect=lambda: dict(disabled)), \
             patch.object(server, 'job_status', return_value={'loaded': True, 'state': 'running', 'pid': '44'}), \
             patch.object(server, 'ensure_keyboard_tuning'), \
             patch.object(server, 'application_ids', return_value=['fixture.app']), \
             patch.object(server, 'audit', return_value={}):
            server.apply()
            baseline = (self.state / 'baseline.json').read_bytes()
            calls.clear()
            server.apply()
            self.assertEqual((self.state / 'baseline.json').read_bytes(), baseline)
            self.assertFalse(any('bootout' in call or 'kickstart' in call for call in calls))
            self.assertEqual(json.loads((self.state / 'applied.json').read_text())['deferred_running_jobs'], [label])

    def test_core_services_cannot_be_disabled(self):
        self.assertFalse(set(server.OPTIONAL) & {'com.taylor.op-agent', 'com.taylor.dotfiles-path',
            'com.taylor.tailscale-app', 'com.taylor.caffeinate', 'com.taylor.carter-lock-on-login', 'com.taylor.keyrepeat'})

    def test_keyboard_tuning_is_reenabled_without_restarting_a_loaded_job(self):
        label = 'com.taylor.keyrepeat'
        p = self.home / 'Library/LaunchAgents' / (label + '.plist')
        p.parent.mkdir(parents=True)
        p.write_bytes(plistlib.dumps({'Label': label}))
        server.run.side_effect = None
        server.run.return_value = subprocess.CompletedProcess([], 0, '')
        with patch.object(server, 'disabled_jobs', return_value={label: True}), \
             patch.object(server, 'job_status', return_value={'loaded': True, 'state': 'running', 'pid': '12'}):
            server.ensure_keyboard_tuning()
        self.assertEqual(server.run.call_count, 1)
        self.assertIn('enable', server.run.call_args.args[0])

    def test_disabled_overrides_support_current_and_legacy_launchctl_output(self):
        server.run.side_effect = None
        for true, false in [('disabled', 'enabled'), ('true', 'false')]:
            server.run.return_value = subprocess.CompletedProcess([], 0,
                f'disabled services = {{\n\t"optional" => {true}\n\t"core" => {false}\n}}')
            self.assertEqual(server.disabled_jobs(), {'optional': True, 'core': False})

    def test_maintenance_repeat_does_not_restart_a_running_job(self):
        label = server.MAINTENANCE['resource-monitor']
        directory = self.home / 'Library/LaunchAgents'
        directory.mkdir(parents=True)
        (directory / (label + '.plist')).write_bytes(plistlib.dumps({'Label': label}))
        server.run.side_effect = None
        server.run.return_value = subprocess.CompletedProcess([], 0, '')
        with patch.object(server, 'job_status', return_value={'loaded': True, 'state': 'running', 'pid': '12'}):
            server.maintenance('start', 'resource-monitor')
            server.maintenance('start', 'resource-monitor')
            result = server.maintenance('end')
        self.assertEqual(result['deferred_running_jobs'], [label])
        self.assertFalse(any('kickstart' in c.args[0] or 'bootout' in c.args[0] for c in server.run.call_args_list))

    def test_failed_maintenance_start_restores_disabled_policy_and_keeps_journal(self):
        label = server.MAINTENANCE['resource-monitor']
        directory = self.home / 'Library/LaunchAgents'
        directory.mkdir(parents=True)
        (directory / (label + '.plist')).write_bytes(plistlib.dumps({'Label': label}))
        calls = []
        def command(args, check=False):
            calls.append(args)
            if 'bootstrap' in args:
                raise subprocess.CalledProcessError(1, args)
            return subprocess.CompletedProcess(args, 0, '')
        server.run.side_effect = command
        with patch.object(server, 'job_status', return_value={'loaded': False}), \
             patch.object(server, 'disabled_jobs', return_value={label: True}):
            with self.assertRaises(subprocess.SubprocessError):
                server.maintenance('start', 'resource-monitor')
        self.assertTrue(any('disable' in call for call in calls))
        self.assertTrue(json.loads((self.state / 'maintenance.json').read_text())['pending_operation']['failed'])

    def test_restoration_preserves_subsequent_user_changes(self):
        server.private_json(self.state / 'baseline.json', {'preferences': {'d/k':
            {'domain': 'd', 'key': 'k', 'existed': True, 'value': True, 'applied': False}}, 'jobs': {}})
        with patch.object(server, 'domain_values', return_value={'k': 'subsequent user choice'}):
            self.assertEqual(server.restore()['conflicts_preserved'], ['d/k'])
        server.run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
