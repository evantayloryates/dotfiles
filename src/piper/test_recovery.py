import json
import subprocess
import unittest
from unittest.mock import patch
import recovery

IP = "100.83.162.46"


def network():
    return dict(BackendState="Running", CurrentTailnet={"Name": "trainwithkickoff.com"},
                Self={}, Peer={"node": dict(TailscaleIPs=[IP], Tags=["tag:piper"], Online=True)})


def reply(state):
    return subprocess.CompletedProcess([], 0, json.dumps(state).encode(), b"")


class Recovery(unittest.TestCase):
    @patch("recovery.banner")
    @patch("recovery.subprocess.run")
    def test_block_unsafe_targets(self, run, banner):
        for key, value, reason in [
            ("BackendState", "Stopped", "stopped"),
            ("CurrentTailnet", {"Name": "personal"}, "wrong_tailnet"),
            ("Peer", {}, "missing_tagged_peer"),
            ("Peer", {"p": {"TailscaleIPs": [IP]}}, "missing_tagged_peer"),
            ("Peer", {"p": {"TailscaleIPs": ["100.64.0.1"], "Tags": ["tag:piper"]}}, "missing_tagged_peer"),
        ]:
            run.return_value = reply(dict(network(), **{key: value}))
            self.assertEqual(recovery.sample(IP)["network"], reason)
        banner.assert_not_called()

    @patch("recovery.subprocess.run")
    def test_cli_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired("tailscale", 5)
        self.assertEqual(recovery.sample(IP)["network"], "cli_unavailable")

    @patch("recovery.banner", return_value="ready")
    @patch("recovery.subprocess.run")
    def test_fresh_session(self, run, banner):
        for result, expect in [(b"Permission denied", "auth_failed"),
                               (b"Host key verification failed", "host_key_unverified"),
                               (b"IDENTIFICATION HAS CHANGED", "host_key_changed"),
                               (b"", "identity_or_command_failed"),
                               (b"PIPER_OK", "verified")]:
            run.side_effect = [reply(network()), subprocess.CompletedProcess(
                [], int(result != b"PIPER_OK"), result, result)]
            self.assertEqual(recovery.sample(IP)["command"], expect)
            self.assertIn("-oStrictHostKeyChecking=yes", run.call_args.args[0])

    @patch("recovery.banner", return_value="TimeoutError")
    @patch("recovery.subprocess.run")
    def test_no_auth_without_listener(self, run, banner):
        run.return_value = reply(network())
        self.assertEqual(recovery.sample(IP)["command"], "unavailable")
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
