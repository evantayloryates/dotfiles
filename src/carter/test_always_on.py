"""Availability provisioning must not target clients or disturb live sessions."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('always_on', Path(__file__).with_name('always_on.py'))
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)


class AlwaysOnTests(unittest.TestCase):
    def test_wrong_host_and_root_refused(self):
        with patch.object(profile.platform, 'system', return_value='Darwin'), \
             patch.object(profile.socket, 'gethostname', return_value='penelope'), \
             patch.object(profile.os, 'geteuid', return_value=501), \
             patch.object(profile, 'run', return_value=subprocess.CompletedProcess([], 0, 'penelope\n')):
            with self.assertRaises(RuntimeError):
                profile.require_carter()
        with patch.object(profile.os, 'geteuid', return_value=0), \
             patch.object(profile, 'run', return_value=subprocess.CompletedProcess([], 0, 'carter\n')):
            with self.assertRaises(RuntimeError):
                profile.require_carter()

    def test_plist_repeat_is_noop_and_replacement_preserves_original(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'agent.plist'
            self.assertTrue(profile.install_plist(path, {'Label': 'test'}))
            before = path.stat().st_mtime_ns
            original = path.read_bytes()
            self.assertFalse(profile.install_plist(path, {'Label': 'test'}))
            self.assertEqual(path.stat().st_mtime_ns, before)
            profile.install_plist(path, {'Label': 'new'})
            backups = list(path.parent.glob('*.before-carter-*'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), original)

    def test_live_caffeinate_is_not_restarted(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(profile.Path, 'home', return_value=Path(directory)), \
             patch.object(profile, 'run', return_value=subprocess.CompletedProcess([], 0, '')) as run:
            profile.user_setup()
            run.reset_mock()
            profile.user_setup()
            calls = [str(a) for call in run.call_args_list for a in call.args[0]]
            self.assertNotIn('bootout', calls)
            self.assertNotIn('bootstrap', calls)
            self.assertNotIn('sudo', calls)
            self.assertFalse((Path(directory) / f'Library/LaunchAgents/{profile.LOCK}.plist').exists())

    def test_power_already_configured_never_requests_sudo_or_changes_schedules(self):
        with patch.object(profile, 'power_settings', return_value=profile.POWER.copy()), \
             patch.object(profile, 'run', return_value=subprocess.CompletedProcess([], 1, '')), \
             patch.object(profile, 'configure_standard_screen_sharing'), \
             patch.object(profile.subprocess, 'run') as run:
            profile.power_setup()
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
