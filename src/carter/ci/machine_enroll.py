#!/usr/bin/env python3
"""One-time System Keychain import; secret arrives on stdin, never in argv/file.

The GUI administrator authorization belongs to Taylor. A root helper alone may
read the private, temporary enrollment socket. Runtime never displays UI.
"""
import ctypes
import json
import os
from pathlib import Path
import secrets
import plistlib
import re
import shlex
import socket
import subprocess
import sys
import time

BASE = Path('/Users/taylor/Library/Application Support/carter-ci')
TAG = 'live.yates.carter.ci.github-app'
HELPER = BASE / 'keychain-helper'


def enroll():
    if Path.home() != Path('/Users/taylor') or os.getuid() != 501:
        raise RuntimeError('Carter user required')
    if subprocess.run([str(HELPER), 'probe', TAG], capture_output=True).returncode == 0:
        print(json.dumps({'already_enrolled': True}))
        return
    pem = sys.stdin.buffer.read(16385)
    if len(pem) > 16384 or b'PRIVATE KEY-----' not in pem:
        raise RuntimeError('invalid enrollment input')
    os.umask(0o077)
    path = BASE / ('enroll-' + secrets.token_hex(4) + '.sock')
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    path.chmod(0o600)
    listener.listen(2)
    listener.settimeout(1)
    command = ' '.join(shlex.quote(item) for item in [str(HELPER), 'import-socket', TAG, str(path)])
    script = 'do shell script ' + json.dumps(command) + ' with administrator privileges'
    # SSH is a noninteractive security session (Authorization error -60007).
    # Bootstrap this one-shot prompt in Carter's existing Aqua login session.
    label = 'com.taylor.carter-ci-enrollment.' + secrets.token_hex(4)
    target = 'gui/501/' + label
    definition = BASE / (label + '.plist')
    output = BASE / (label + '.out')
    error = BASE / (label + '.err')
    definition.write_bytes(plistlib.dumps({'Label':label, 'ProgramArguments':['/usr/bin/osascript','-e',script],
        'RunAtLoad':True, 'LimitLoadToSessionType':'Aqua',
        'StandardOutPath':str(output),'StandardErrorPath':str(error)}))
    definition.chmod(0o600)
    subprocess.run(['/bin/launchctl','bootstrap','gui/501',str(definition)], capture_output=True, check=True)
    def finished():
        state = subprocess.run(['/bin/launchctl','print',target],capture_output=True,text=True).stdout
        return re.search(r'last exit code = (-?\d+)',state)
    sent = False
    try:
        end = time.monotonic() + 300
        while time.monotonic() < end and not finished():
            try:
                channel, _ = listener.accept()
            except socket.timeout:
                continue
            with channel:
                uid, gid = ctypes.c_uint(), ctypes.c_uint()
                status = ctypes.CDLL(None).getpeereid(channel.fileno(), ctypes.byref(uid), ctypes.byref(gid))
                if status != 0 or uid.value != 0:
                    continue
                channel.settimeout(5)
                channel.sendall(pem)
                channel.shutdown(socket.SHUT_WR)
                sent = True
                break
        pem = b''
        if not sent:
            codes = re.findall(rb'\((-?\d+)\)', error.read_bytes() if error.exists() else b'')
            print(json.dumps({'os_error_codes': [int(c) for c in codes]}), flush=True)
            raise RuntimeError('administrator enrollment not completed')
        until = time.monotonic() + 30
        while time.monotonic() < until and not finished():
            time.sleep(.2)
        result = finished()
        if not result or result.group(1) != '0':
            detail = error.read_bytes() if error.exists() else b''
            codes = re.findall(rb'[a-z_]+:-?\d+', detail)
            print(json.dumps({'native_import_exit':result.group(1) if result else 'timeout',
                              'diagnostics':[c.decode() for c in codes]}),flush=True)
            raise RuntimeError('native key import failed')
        receipt = BASE / 'enrolled.json'
        receipt.write_text(json.dumps({'key_tag':TAG, 'enrolled_at':time.time()}))
        receipt.chmod(0o600)
        probe = subprocess.run([str(HELPER), 'probe', TAG], capture_output=True, timeout=10)
        if probe.returncode:
            raise RuntimeError('noninteractive machine signing unavailable')
        print(json.dumps({'enrolled': True, 'noninteractive_signing': True}), flush=True)
    finally:
        listener.close()
        path.unlink(missing_ok=True)
        subprocess.run(['/bin/launchctl','bootout',target],capture_output=True)
        for own_file in (definition, output, error):
            own_file.unlink(missing_ok=True)



if __name__ == '__main__':
    enroll()
