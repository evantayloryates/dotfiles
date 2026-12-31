#!/usr/bin/python3 -I
"""Lease an empty private file, guarded by a transient macOS launchd job."""

import argparse
import contextlib
import fcntl
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

TTL = 15 * 60
PREFIX = "com.taylor.agent-auth."
NAME = re.compile(re.escape(PREFIX) + r"([0-9a-f]{32})\.(\d+)\.(\d+)")
FILE = "payload"
ENV = {"PATH": "/usr/bin:/bin"}
SCRIPT = str(Path(__file__).resolve())


class Unsafe(Exception):
    pass


def private_dir(info):
    return (
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == 0o700
    )


def root():
    # Never accept a caller-supplied TMPDIR, even for the orphan sweep.
    place = Path(
        subprocess.check_output(
            ["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"],
            env=ENV,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
    ).resolve(strict=True)
    if not private_dir(place.lstat()):
        raise Unsafe
    return place


def launch(*args):
    return (
        subprocess.run(
            ["/bin/launchctl", *args],
            env=ENV,
            timeout=8,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


@contextlib.contextmanager
def lease(base, path):
    folder = path.parent
    match = NAME.fullmatch(folder.name)
    if not match or path.name != FILE or folder.parent != base:
        raise Unsafe
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not private_dir(os.fstat(fd)):
            raise Unsafe
        yield fd, (int(match[2]), int(match[3]))
    finally:
        os.close(fd)


def inspect(fd, identity):
    info = os.stat(FILE, dir_fd=fd, follow_symlinks=False)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or identity != (info.st_dev, info.st_ino)
    ):
        raise Unsafe
    return info


def remaining(info):
    return min(TTL, TTL - (time.time() - info.st_mtime))


def active(fd):
    # Only our watchdog holds an exclusive lock on this directory.
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    fcntl.flock(fd, fcntl.LOCK_UN)
    return False


def unlink(fd, identity, folder):
    inspect(fd, identity)
    os.unlink(FILE, dir_fd=fd)
    # No recursive deletion, even for our own temporary directory.
    if os.path.samestat(folder.lstat(), os.fstat(fd)):
        folder.rmdir()


def watch(base, path):
    folder = path.parent
    if not NAME.fullmatch(folder.name) or folder.parent != base or path.name != FILE:
        raise Unsafe
    try:
        with lease(base, path) as (fd, identity):
            inspect(fd, identity)
            fcntl.flock(fd, fcntl.LOCK_EX)
            previous = None
            while True:
                info = inspect(fd, identity)
                if info.st_mtime_ns != previous:
                    previous = info.st_mtime_ns
                    deadline = time.monotonic() + remaining(info)
                wait = min(remaining(info), deadline - time.monotonic())
                if wait <= 0:
                    if inspect(fd, identity).st_mtime_ns != previous:
                        continue
                    unlink(fd, identity, folder)
                    break
                time.sleep(min(wait, 2))
    except FileNotFoundError:
        # Handle a tool deleting its own payload. Never recurse into a folder.
        with contextlib.suppress(OSError):
            folder.rmdir()
    except Unsafe:
        pass  # Something else occupies the path. Leave it alone.
    launch("remove", folder.name)


def arm(fd, path):
    label = path.parent.name
    if not launch(
        "submit",
        "-l",
        label,
        "--",
        "/usr/bin/python3",
        "-I",
        "-B",
        SCRIPT,
        "_watch",
        str(path),
    ):
        raise Unsafe
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if active(fd) and launch("list", label):
            return
        time.sleep(0.05)
    raise Unsafe


def reap(base):
    # Transient jobs do not survive logout. Re-arm young abandoned files.
    for folder in base.glob(PREFIX + "*"):
        if not NAME.fullmatch(folder.name):
            continue
        path = folder / FILE
        try:
            with lease(base, path) as (fd, identity):
                if active(fd):
                    continue
                info = inspect(fd, identity)
                if remaining(info) <= 0:
                    unlink(fd, identity, folder)
                elif not launch("list", folder.name):
                    arm(fd, path)
        except (OSError, Unsafe, subprocess.SubprocessError):
            print(
                "Skipped an unverifiable or unavailable temporary lease.",
                file=sys.stderr,
            )


def create(base):
    token = PREFIX + secrets.token_hex(16)
    folder = base / token
    folder.mkdir(mode=0o700)
    try:
        fd = os.open(
            folder / FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600
        )
        try:
            info = os.fstat(fd)
        finally:
            os.close(fd)
        # Encode identity in the random container name, never in the payload.
        folder = folder.rename(base / f"{token}.{info.st_dev}.{info.st_ino}")
        path = folder / FILE
        with lease(base, path) as (fd, identity):
            arm(fd, path)
            ready = inspect(fd, identity)
            if ready.st_size or stat.S_IMODE(ready.st_mode) != 0o600 or not active(fd):
                raise Unsafe
        return path
    except BaseException:
        # No path has been released yet. Roll back our empty file only.
        with contextlib.suppress(OSError):
            if "info" in locals() and os.path.samestat((folder / FILE).lstat(), info):
                (folder / FILE).unlink()
            folder.rmdir()
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            launch("remove", folder.name)
        raise


def verify(fd, identity):
    info = inspect(fd, identity)
    if not active(fd) or remaining(info) <= 0 or stat.S_IMODE(info.st_mode) != 0o600:
        raise Unsafe
    return info


def append(fd, identity, stream):
    # No O_CREAT or O_TRUNC. A late writer cannot resurrect an expired file.
    verify(fd, identity)
    out = os.open(
        FILE, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd
    )
    with os.fdopen(out, "ab") as dest:
        if not os.path.samestat(os.fstat(out), verify(fd, identity)):
            raise Unsafe
        shutil.copyfileobj(stream, dest)
    verify(fd, identity)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["create", "status", "append", "cleanup", "reap", "_watch"]
    )
    parser.add_argument("path", type=Path, nargs="?")
    args = parser.parse_args()
    base = root()
    if args.action in ("create", "reap") and args.path is None:
        reap(base)
        if args.action == "create":
            print(create(base))
    elif args.path and args.action == "_watch":
        watch(base, args.path)
    elif args.path and args.action in ("status", "append", "cleanup"):
        with lease(base, args.path) as (fd, identity):
            if args.action == "cleanup":
                unlink(fd, identity, args.path.parent)
                launch("remove", args.path.parent.name)
                print("removed")
            elif args.action == "append":
                if sys.stdin.isatty():
                    raise Unsafe
                append(fd, identity, sys.stdin.buffer)
            else:
                verify(fd, identity)
                print("armed")
    else:
        raise Unsafe


if __name__ == "__main__":
    try:
        main()
    except (Unsafe, OSError, subprocess.SubprocessError):
        sys.exit(
            "Temporary lease failed. Do not write secrets. Check the watcher and file identity."
        )
