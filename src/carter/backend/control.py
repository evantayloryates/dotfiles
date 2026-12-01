#!/usr/bin/env python3
"""Carter CLI over existing SSH + same-user private admin socket; no new secret."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time
import uuid

BASE=Path('/Users/taylor/Library/Application Support/carter-backend')


def local(message):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as channel:
        channel.settimeout(40);channel.connect(str(BASE/'admin.sock'))
        channel.sendall(json.dumps(message).encode()+b'\n')
        with channel.makefile('rb') as file:raw=file.readline(65537)
    if len(raw)>65536:raise RuntimeError('oversized_reply')
    return json.loads(raw)


def call(message):
    if platform.node().split('.')[0].lower()=='carter':return local(message)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import carter
    config=carter.host_config()
    if any(name.split('.')[0]=='carter' for name in carter.local_names()):return local(message)
    carter.guard(config)
    import shlex
    command=shlex.join(['/usr/bin/python3',str(BASE/'source/control.py'),'--request-stdin'])
    result=subprocess.run(carter.ssh_args(config)+[command],input=json.dumps(message)+'\n',capture_output=True,text=True,timeout=45)
    if result.returncode:raise RuntimeError('Carter control failed')
    return json.loads(result.stdout)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request-stdin',action='store_true')
    parser.add_argument('command',nargs='?',choices=('status','poll','dev','dev-call','dev-stop','install'))
    parser.add_argument('--app',default='pics');parser.add_argument('--source',type=Path)
    parser.add_argument('--watch',action='store_true');parser.add_argument('--ttl',type=int,default=7200)
    args=parser.parse_args()
    if args.request_stdin:
        raw=sys.stdin.buffer.readline(100001)
        if len(raw)>100000:raise RuntimeError('oversized_request')
        print(json.dumps(local(json.loads(raw))));return
    if args.command=='install':
        if platform.node().split('.')[0].lower()=='carter':
            from install import install
            install();return
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import carter,shlex
        config=carter.host_config();carter.guard(config)
        command=shlex.join(['/usr/bin/python3','-B','/Users/'+config['user']+'/dotfiles/src/carter/backend/install.py'])
        raise SystemExit(subprocess.call(carter.ssh_args(config)+[command]))
    if args.command=='dev':
        if not args.source:parser.error('--source points to the app carter directory')
        prior=None
        try:
            while True:
                manifest=(args.source/'release.json').read_bytes();source=(args.source/'responses.py').read_bytes()
                stamp=hashlib.sha256(manifest+source).hexdigest()
                if stamp!=prior:
                    result=call({'action':'dev-sync','app':args.app,'manifest':json.loads(manifest),
                         'files':{'responses.py':base64.b64encode(source).decode()},'ttl_seconds':args.ttl})
                    print(json.dumps(result),flush=True);prior=stamp
                    if not result['ok'] and not args.watch:raise SystemExit(1)
                if not args.watch:return
                time.sleep(.4)
        except KeyboardInterrupt:return
    if args.command=='dev-call':
        message={'action':'dev-call','app':args.app,'request':{'operation':'thumbnail','request_id':uuid.uuid4().hex}}
    else:message={'action':args.command or 'status','app':args.app}
    result=call(message);print(json.dumps(result,indent=2));raise SystemExit(0 if result['ok'] else 1)


if __name__=='__main__':main()
