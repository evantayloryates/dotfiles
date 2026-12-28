"""Observe, never repair or restart. Each sample opens a fresh SSH session."""
import argparse
import concurrent.futures
import datetime
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

CLI = Path(__file__).resolve().parents[2] / "bin/piper"


def banner(address, port, expected):
    try:
        with socket.create_connection((address, port), timeout=5) as sock:
            data = sock.makefile("rb").read(len(expected))
        return "ready" if data == expected else "unexpected_banner"
    except OSError as exc:
        return type(exc).__name__


def shell():
    # No TOFU, password prompts, multiplexed connections, or remote mutations.
    cmd = [str(CLI), "ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
           "-oControlPath=none", "-T", "-n",
           'test "$(id -un)" = taylor && test "$(scutil --get LocalHostName)" = piper && echo PIPER_OK']
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=14)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return type(exc).__name__
    if result.returncode == 0 and result.stdout.splitlines()[-1:] == [b"PIPER_OK"]:
        return "verified"
    for needle, code in [(b"Host key verification failed", "host_key_unverified"),
                         (b"IDENTIFICATION HAS CHANGED", "host_key_changed"),
                         (b"Permission denied", "auth_failed"),
                         (b"Connection refused", "refused")]:
        if needle in result.stderr:
            return code
    return "identity_or_command_failed"


def sample(address):
    row = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    try:
        result = subprocess.run(["tailscale", "status", "--json"], capture_output=True,
                                check=True, timeout=5)
        state = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return dict(row, network="cli_unavailable")
    if state.get("BackendState") != "Running":
        return dict(row, network="stopped")
    if (state.get("CurrentTailnet") or {}).get("Name") != "trainwithkickoff.com":
        return dict(row, network="wrong_tailnet")
    peer = next((p for p in (state.get("Peer") or {}).values()
                 if address in (p.get("TailscaleIPs") or []) and
                 "tag:piper" in (p.get("Tags") or [])), None)
    if not peer:
        return dict(row, network="missing_tagged_peer")
    row.update(network="matched", online=peer.get("Online"),
               peer_key_expiry=peer.get("KeyExpiry"),
               local_key_expiry=state["Self"].get("KeyExpiry"))
    with concurrent.futures.ThreadPoolExecutor(2) as workers:
        rfb = workers.submit(banner, address, 5900, b"RFB ")
        ssh = workers.submit(banner, address, 22, b"SSH-")
        row["ssh"] = ssh.result()
        row["command"] = shell() if row["ssh"] == "ready" else "unavailable"
        row["rfb"] = rfb.result()
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("--samples", type=int, choices=range(1, 1441), metavar="1..1440", default=1)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    if args.interval < 10:
        parser.error("minimum interval is 10 seconds")
    for i in range(args.samples):
        start = time.monotonic()
        row = sample(args.address)
        print(json.dumps(row), flush=True)
        if i + 1 < args.samples:
            time.sleep(max(0, args.interval - (time.monotonic() - start)))
    return 0 if row.get("command") == "verified" else 1


if __name__ == "__main__":
    sys.exit(main())
