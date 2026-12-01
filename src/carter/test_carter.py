"""Exercise connection safety and dispatch without connecting to a desktop."""
import contextlib
import importlib.util
import io
import ipaddress
import json
import plistlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('carter', Path(__file__).with_name('carter.py'))
carter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(carter)


class CarterTests(unittest.TestCase):
    def test_backend_dispatch_preserves_arguments_and_uses_its_local_self_guard(self):
        with patch.object(carter.subprocess,'call',return_value=0) as call:
            self.assertEqual(carter.main(['backend','dev','--source','/a path']),0)
            self.assertEqual(call.call_args.args[0],[carter.sys.executable,
                str(carter.ROOT/'backend/control.py'),'dev','--source','/a path'])

    def test_standard_screen_sharing_repeat_never_requests_sudo(self):
        data = plistlib.dumps({'hostSettings': {'preventHighPerformanceConnections': True}})
        with patch.object(carter, 'local_names', return_value={'carter'}), \
             patch.object(carter.platform, 'system', return_value='Darwin'), \
             patch.object(carter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, data)) as run:
            carter.configure_standard_screen_sharing()
            self.assertEqual(run.call_count, 1)
            self.assertNotIn('sudo', run.call_args.args[0])

    def test_standard_screen_sharing_merges_one_key_and_verifies_persistence(self):
        with patch.object(carter, 'local_names', return_value={'carter.local'}), \
             patch.object(carter.platform, 'system', return_value='Darwin'), \
             patch.object(carter, 'standard_screen_sharing_enabled', side_effect=[False, True]), \
             patch.object(carter.subprocess, 'run') as run:
            carter.configure_standard_screen_sharing()
            self.assertEqual(run.call_args.args[0], ['sudo', '/usr/bin/defaults', 'write',
                carter.SCREEN_SHARING_DOMAIN, 'hostSettings', '-dict-add',
                'preventHighPerformanceConnections', '-bool', 'true'])

    def test_standard_server_setting_refuses_client_before_any_write(self):
        with patch.object(carter, 'local_names', return_value={'penelope'}), \
             patch.object(carter.platform, 'system', return_value='Darwin'), \
             patch.object(carter.subprocess, 'run') as run:
            with self.assertRaises(carter.Refused):
                carter.configure_standard_screen_sharing()
            run.assert_not_called()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = {'name': 'carter', 'host': '192.168.1.185', 'user': 'evan'}

    def test_self_guard_refuses_carter_names_even_with_different_endpoint(self):
        for name in ('carter', 'CARTER', 'carter.local', 'carter.taile8fdd0.ts.net'):
            with self.subTest(name=name), patch.object(carter, 'local_names', return_value={name.lower()}):
                with self.assertRaisesRegex(carter.Refused, 'itself'):
                    carter.guard(self.config)

    def test_self_guard_refuses_local_ip_loopback_and_local_dns_alias(self):
        for address in ('192.168.1.185', '127.0.0.1', '::1', '0.0.0.0', '::'):
            with self.subTest(address=address), \
                 patch.object(carter, 'local_names', return_value={'macmini.local'}), \
                 patch.object(carter, 'local_addresses', return_value={ipaddress.ip_address('192.168.1.185')}), \
                 patch.object(carter, 'resolve', return_value={ipaddress.ip_address(address)}):
                with self.assertRaises(carter.Refused):
                    carter.guard(dict(self.config, host='carter.example'))

    def test_guard_allows_remote_and_fails_closed_when_interfaces_unavailable(self):
        with patch.object(carter, 'local_names', return_value={'penelope'}), \
             patch.object(carter, 'resolve', return_value={ipaddress.ip_address('192.168.1.185')}), \
             patch.object(carter, 'local_addresses', return_value={ipaddress.ip_address('192.168.1.174')}):
            carter.guard(self.config)
        with patch.object(carter, 'platform') as system, patch.object(carter, 'capture', return_value=''):
            system.system.return_value = 'Darwin'
            with self.assertRaisesRegex(carter.Refused, 'unchecked'):
                carter.local_addresses()

    def test_all_connection_commands_stop_before_network_or_subprocess_on_self(self):
        cases = [('check',), ('vnc',), ('vnc', '--check'), ('ssh',), ('sh', 'true'),
                 ('run', 'true'), ('status',), ('setup', '--user', 'evan')]
        with patch.object(carter, 'host_config', return_value=self.config), \
             patch.object(carter, 'guard', side_effect=carter.Refused('self')), \
             patch.object(carter.subprocess, 'call') as call, \
             patch.object(carter, 'probe') as probe:
            for args in cases:
                with self.subTest(args=args), self.assertRaises(carter.Refused):
                    carter.main(args)
            call.assert_not_called()
            probe.assert_not_called()

    def test_run_preserves_remote_argument_boundaries_and_sh_is_explicit_script(self):
        with patch.object(carter, 'host_config', return_value=self.config), \
             patch.object(carter, 'guard'), \
             patch.object(carter, 'ssh_args', return_value=['ssh', 'carter']), \
             patch.object(carter.subprocess, 'call', return_value=0) as call:
            carter.main(['run', 'printf', '%s', 'two words', '$(false)', ''])
            self.assertEqual(call.call_args.args[0][-1], "printf %s 'two words' '$(false)' ''")
            carter.main(['sh', 'uname -m; uptime'])
            self.assertEqual(call.call_args.args[0][-1], 'uname -m; uptime')

    def test_ssh_requires_known_username_and_existing_private_key(self):
        with patch.object(carter, 'guard'), patch.object(carter, 'KEY', self.home / 'key'):
            with self.assertRaisesRegex(carter.Refused, 'username'):
                carter.ssh_args(dict(self.config, user=None))
            with self.assertRaisesRegex(carter.Refused, 'client key'):
                carter.ssh_args(self.config)

    def test_setup_reuses_existing_key_and_preserves_private_contents(self):
        key = self.home / 'key'
        key.write_text('private fixture')
        Path(str(key) + '.pub').write_text('ssh-ed25519 PUBLIC fixture\n')
        config_file = self.home / 'config.json'
        with patch.object(carter, 'guard'), patch.object(carter, 'KEY', key), \
             patch.object(carter, 'CONFIG', config_file), \
             patch.object(carter.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()):
            carter.setup(self.config, 'evan', None)
            carter.setup(self.config, 'evan', None)
            run.assert_not_called()
        self.assertEqual(key.read_text(), 'private fixture')
        self.assertEqual(json.loads(config_file.read_text()), {'user': 'evan'})
        self.assertEqual(config_file.stat().st_mode & 0o777, 0o600)

    def test_legacy_lan_default_migrates_but_explicit_override_is_preserved(self):
        config_file = self.home / 'config.json'
        canonical = dict(self.config, host='carter.tail.ts.net', lan_host='192.168.1.185')
        with patch.object(carter, 'CONFIG', config_file), \
             patch.object(carter.Path, 'read_text', autospec=True) as read:
            config_file.touch()
            read.side_effect = [json.dumps(canonical), json.dumps({'host':'192.168.1.185','user':'evan'})]
            self.assertEqual(carter.host_config()['host'], 'carter.tail.ts.net')
            read.side_effect = [json.dumps(canonical), json.dumps({'host':'192.168.1.185','user':'evan','host_explicit':True})]
            self.assertEqual(carter.host_config()['host'], '192.168.1.185')

    def test_protocol_probe_rejects_an_unrelated_service(self):
        with patch.object(carter.socket, 'create_connection') as connect:
            connect.return_value.__enter__.return_value.recv.return_value = b'HTTP/1.1 200 OK'
            self.assertFalse(carter.probe('carter', 5900)['ready'])

    def test_server_setup_preserves_existing_restricted_authorization(self):
        directory = self.home / '.ssh'
        directory.mkdir()
        public = (carter.ROOT / 'authorized_keys/penelope.pub').read_text().strip()
        existing = 'restrict,from="192.168.1.0/24" ' + public + '\n# unrelated existing entry\n'
        authorized = directory / 'authorized_keys'
        authorized.write_text(existing)
        with patch.object(carter.Path, 'home', return_value=self.home), \
             patch.object(carter.platform, 'system', return_value='Darwin'), \
             patch.object(carter.os, 'geteuid', return_value=501), \
             patch.object(carter, 'local_addresses', return_value={ipaddress.ip_address('192.168.1.185')}), \
             patch.object(carter, 'capture', return_value='evan'), \
             patch.object(carter, 'configure_standard_screen_sharing'), \
             contextlib.redirect_stdout(io.StringIO()):
            carter.server_setup(False)
            carter.server_setup(False)
        self.assertEqual(authorized.read_text(), existing)
        self.assertEqual(authorized.stat().st_mode & 0o777, 0o600)

    def test_server_bootstrap_cannot_run_on_an_unrelated_client(self):
        with patch.object(carter.platform, 'system', return_value='Darwin'), \
             patch.object(carter.os, 'geteuid', return_value=501), \
             patch.object(carter, 'local_addresses', return_value={ipaddress.ip_address('192.168.1.174')}):
            with self.assertRaisesRegex(carter.Refused, 'reserved LAN address'):
                carter.server_setup(False)

    def test_check_requires_authenticated_ssh_and_vnc(self):
        key = self.home / 'key'
        key.touch()
        with patch.object(carter, 'guard'), patch.object(carter, 'KEY', key), \
             patch.object(carter, 'probe', return_value={'ready': True}), \
             patch.object(carter, 'ssh_args', return_value=['ssh', 'carter']), \
             patch.object(carter.subprocess, 'run', return_value=subprocess.CompletedProcess([], 255, '', 'denied')), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(carter.check(self.config), 1)
        self.assertFalse(json.loads(output.getvalue())['authenticated_ssh'])


if __name__ == '__main__':
    unittest.main()
