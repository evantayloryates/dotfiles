"""Deliver a current 1Password OTP directly to a reviewed local stdin consumer."""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

OP = "/Users/taylor/dotfiles/bin/op"


class HandoffError(Exception):
    """Only fixed, safe messages may cross this boundary."""


def deliver(account, vault, item, consumer, *, run=subprocess.run):
    for identifier in (account, vault, item):
        if not re.fullmatch(r"[a-zA-Z0-9]{26}", identifier):
            raise HandoffError(
                "Use verified account, vault and authenticator item IDs."
            )
    if not consumer or not Path(consumer[0]).is_absolute():
        raise HandoffError("Specify the absolute path of the reviewed stdin consumer.")
    result = run(
        [OP, "item", "get", item, "--account", account, "--vault", vault, "--otp"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=dict(os.environ, OP_BROKER_CALLER="taylor-agent-auth-otp"),
        timeout=90,
    )
    if result.returncode == 125:
        raise HandoffError(
            "Broker unavailable. Check op-audit status and broker guidance."
        )
    if result.returncode:
        raise HandoffError(
            "No code delivered. Check item scope or 1Password authorization."
        )
    code = result.stdout.rstrip(b"\r\n")
    if not re.fullmatch(rb"[0-9]{6,8}", code):
        raise HandoffError("Unexpected code format. No code delivered.")
    completed = run(
        consumer,
        input=code,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=25,
    )
    if completed.returncode:
        raise HandoffError("Consumer failed. Verify challenge status before retrying.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("account", "vault", "item"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument(
        "consumer",
        nargs=argparse.REMAINDER,
        help="-- /absolute/reviewed/program [non-secret arguments]",
    )
    args = parser.parse_args()
    command = args.consumer[1:] if args.consumer[:1] == ["--"] else args.consumer
    try:
        deliver(args.account, args.vault, args.item, command)
    except HandoffError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print(
            "Handoff incomplete. Verify challenge state before retrying.",
            file=sys.stderr,
        )
        return 1
    print("Consumer exited successfully. Check the authenticated identity separately.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
