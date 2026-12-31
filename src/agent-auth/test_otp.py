"""Synthetic OTP only. The broker is always replaced by a test double."""

import io
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import otp


class OtpTests(unittest.TestCase):
    ids = ("a" * 26, "v" * 26, "t" * 26)
    sink = ("/usr/bin/false",)

    def test_scoped_separate_generator_and_private_delivery(self):
        seen = []

        def runner(command, **kwargs):
            seen.append(command)
            if len(seen) == 1:
                self.assertEqual(
                    command,
                    [
                        "/Users/taylor/dotfiles/bin/op",
                        "item",
                        "get",
                        self.ids[2],
                        "--account",
                        self.ids[0],
                        "--vault",
                        self.ids[1],
                        "--otp",
                    ],
                )
                self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                self.assertTrue(kwargs["env"]["OP_BROKER_CALLER"])
                return subprocess.CompletedProcess(command, 0, b"012345\n")
            self.assertNotIn("012345", repr(command))
            self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            return subprocess.run(command, check=False, **kwargs)

        sink = [
            sys.executable,
            "-c",
            (
                "import sys; data=sys.stdin.buffer.read(); "
                "print(data); print(data,file=sys.stderr); sys.exit(list(data)!=list(range(48,54)))"
            ),
        ]
        otp.deliver(*self.ids, sink, run=runner)
        self.assertEqual(len(seen), 2)

    def test_invalid_or_failed_broker_never_reaches_consumer(self):
        for rc, data in (
            (125, b"123456"),
            (1, b"123456"),
            (0, b"123456\ntrailing"),
            (0, b""),
        ):
            with patch(
                "subprocess.run", return_value=subprocess.CompletedProcess([], rc, data)
            ) as run:
                with self.assertRaises(otp.HandoffError) as err:
                    otp.deliver(*self.ids, self.sink, run=run)
                self.assertEqual(run.call_count, 1)
                self.assertNotIn("123456", str(err.exception))

    def test_consumer_failure_suppresses_output(self):
        with patch(
            "subprocess.run",
            side_effect=[
                subprocess.CompletedProcess([], 0, b"12345678"),
                subprocess.CompletedProcess([], 1),
            ],
        ) as run:
            with self.assertRaisesRegex(otp.HandoffError, "Consumer failed"):
                otp.deliver(*self.ids, self.sink, run=run)
            self.assertEqual(run.call_count, 2)

    def test_argument_validation_and_diagnostics(self):
        for ids, sink in [
            (self.ids, []),
            (self.ids, ["relative"]),
            (("bad", *self.ids[1:]), self.sink),
        ]:
            with self.assertRaises(otp.HandoffError):
                otp.deliver(
                    *ids, sink, run=lambda *a, **k: self.fail("unexpected lookup")
                )
        args = [
            "otp",
            "--account",
            self.ids[0],
            "--vault",
            self.ids[1],
            "--item",
            self.ids[2],
            "--",
            *self.sink,
        ]
        out = io.StringIO()
        with (
            patch.object(sys, "argv", args),
            patch.object(otp, "deliver", side_effect=OSError("123456")),
            redirect_stdout(out),
            redirect_stderr(out),
        ):
            self.assertEqual(otp.main(), 1)
        self.assertNotIn("123456", out.getvalue())


if __name__ == "__main__":
    unittest.main()
