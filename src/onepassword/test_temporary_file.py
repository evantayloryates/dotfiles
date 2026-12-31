"""No vault access, browser, credentials, or live consumers."""

import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import temporary_file as tmp


class LeaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        with patch.object(tmp, "arm"), patch.object(tmp, "active", return_value=True):
            self.path = tmp.create(self.base)

    def test_watch_refusal_rolls_back_before_disclosure(self):
        with (
            patch.object(tmp, "launch", return_value=False),
            self.assertRaises(tmp.Unsafe),
        ):
            tmp.create(self.base)
        self.assertEqual(list(self.base.iterdir()), [self.path.parent])
        with (
            tmp.lease(self.base, self.path) as (fd, identity),
            self.assertRaises(tmp.Unsafe),
        ):
            tmp.append(fd, identity, io.BytesIO(b"fixture"))
        self.assertEqual(self.path.stat().st_size, 0)

    def test_lease_must_be_private(self):
        self.path.chmod(0o644)
        with (
            tmp.lease(self.base, self.path) as (fd, identity),
            patch.object(tmp, "active", return_value=True),
            self.assertRaises(tmp.Unsafe),
        ):
            tmp.append(fd, identity, io.BytesIO(b"fixture"))
        self.path.parent.chmod(0o755)
        with self.assertRaises(tmp.Unsafe), tmp.lease(self.base, self.path):
            pass

    def test_reject_arbitrary_path_and_same_name_replacements(self):
        other = self.base / "private"
        other.write_bytes(b"unrelated")
        with self.assertRaises(tmp.Unsafe), tmp.lease(self.base, other):
            pass
        original = self.path.rename(self.path.with_name("old"))
        for kind in ["regular", "symlink", "hardlink"]:
            with self.subTest(kind=kind):
                if kind == "regular":
                    self.path.write_bytes(b"replacement")
                elif kind == "symlink":
                    self.path.symlink_to(other)
                else:
                    os.link(original, self.path)
                with (
                    tmp.lease(self.base, self.path) as (fd, identity),
                    self.assertRaises(tmp.Unsafe),
                ):
                    tmp.unlink(fd, identity, self.path.parent)
                self.assertTrue(self.path.exists())
                self.path.unlink()
        self.assertEqual(other.read_bytes(), b"unrelated")
        self.assertTrue(original.exists())

    def test_update_resets_900s_deadline_and_self_removes(self):
        now = [self.path.stat().st_mtime]
        start = now[0]
        renewed = []

        def sleep(seconds):
            self.assertGreater(seconds, 0)
            now[0] += seconds
            if not renewed and now[0] >= start + 898:
                self.path.write_bytes(b"fixture")
                os.utime(self.path, (now[0], now[0]))
                renewed.append(self.path.stat().st_mtime)
            self.assertLess(now[0], start + 1801)

        label = self.path.parent.name
        with (
            patch.object(tmp.time, "time", lambda: now[0]),
            patch.object(tmp.time, "monotonic", lambda: now[0]),
            patch.object(tmp.time, "sleep", sleep),
            patch.object(tmp, "launch") as launch,
        ):
            tmp.watch(self.base, self.path)
        self.assertAlmostEqual(now[0] - renewed[0], 900, places=4)
        self.assertFalse(self.path.parent.exists())
        launch.assert_called_once_with("remove", label)

    def test_orphan_recovery(self):
        with (
            patch.object(tmp, "arm") as arm,
            patch.object(tmp, "launch", return_value=False),
        ):
            tmp.reap(self.base)
            arm.assert_called_once()
            os.utime(self.path, (1, 1))
            tmp.reap(self.base)
            self.assertFalse(self.path.parent.exists())
            arm.assert_called_once()


@unittest.skipUnless(
    sys.platform == "darwin" and os.getenv("AUTH_LEASE_SMOKE") == "1",
    "Opt-in transient macOS launchd smoke",
)
class LaunchdTests(unittest.TestCase):
    def cli(self, *args, data=b""):
        proc = subprocess.run(
            ["/usr/bin/python3", "-I", "-B", tmp.SCRIPT, *args],
            input=data,
            check=False,
            capture_output=True,
            timeout=25,
        )
        self.assertNotIn(b"synthetic", proc.stdout + proc.stderr)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.decode().strip()

    def test_after_caller_exit_and_cleanup(self):
        for immediate in (False, True):
            with self.subTest(immediate=immediate):
                path = Path(self.cli("create"))
                label = path.parent.name
                try:
                    self.assertEqual(self.cli("status", path), "armed")
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
                    self.assertEqual(path.stat().st_size, 0)
                    self.assertEqual(self.cli("append", path, data=b"synthetic"), "")
                    self.assertEqual(path.read_bytes(), b"synthetic")
                    if immediate:
                        self.assertEqual(self.cli("cleanup", path), "removed")
                    else:
                        stamp = time.time() - 901
                        os.utime(path, (stamp, stamp))
                    deadline = time.monotonic() + 7
                    while time.monotonic() < deadline:
                        if not path.parent.exists() and not tmp.launch("list", label):
                            break
                        time.sleep(0.1)
                    self.assertFalse(path.parent.exists())
                    self.assertFalse(tmp.launch("list", label))
                finally:
                    if path.exists():
                        self.cli("cleanup", path)
                    if tmp.launch("list", label):
                        tmp.launch("remove", label)
