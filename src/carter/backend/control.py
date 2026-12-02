#!/usr/bin/env python3
"""Carter CLI over existing SSH + same-user private admin socket; no new secret."""
import argparse
import base64
import hashlib
import http.client
import os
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
    parser.add_argument('--control-stdin',action='store_true')
    parser.add_argument('command',nargs='?',choices=('status','poll','dev','dev-call','dev-stop','install','dev-api','dev-api-status','dev-api-stop','infer'))
    parser.add_argument('--app',default='pics');parser.add_argument('--source',type=Path)
    parser.add_argument('--request-file',type=Path);parser.add_argument('--infer-stdin',action='store_true');
    parser.add_argument('--context-file',type=Path)
    parser.add_argument('--watch',action='store_true');parser.add_argument('--ttl',type=int,default=7200)
    args=parser.parse_args()
    if args.control_stdin:
        raw=sys.stdin.buffer.readline(750001)
        if len(raw)>750000:raise RuntimeError('oversized_request')
        print(json.dumps(call(json.loads(raw))));return
    if args.request_stdin:
        raw=sys.stdin.buffer.readline(750001)
        if len(raw)>750000:raise RuntimeError('oversized_request')
        print(json.dumps(local(json.loads(raw))));return
    if args.command=='infer':
        if args.request_file:raw=args.request_file.read_bytes()
        elif args.infer_stdin:raw=sys.stdin.buffer.read(12*1024*1024+1)
        else:parser.error('--request-file or --infer-stdin required')
        if len(raw)>12*1024*1024:raise RuntimeError('oversized_request')
        if platform.node().split('.')[0].lower()!='carter':
            sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import carter,shlex
            config=carter.host_config();carter.guard(config)
            command=shlex.join(['/usr/bin/python3','-B',str(BASE/'source/control.py'),'infer','--app',args.app,'--infer-stdin'])
            result=subprocess.run(carter.ssh_args(config)+[command],input=raw,capture_output=True,timeout=245)
            sys.stdout.buffer.write(result.stdout);raise SystemExit(result.returncode)
        status=local({'action':'dev-api-status','app':args.app})
        if not status['ok'] or not status['result']['running']:raise RuntimeError('development_unavailable')
        appdir=BASE/'development'/args.app
        cfg=json.loads((appdir/'config.json').read_text());ready=json.loads((appdir/'ready.json').read_text())
        channel=http.client.HTTPConnection('127.0.0.1',ready['port'],timeout=230)
        try:
            channel.request('POST','/v1/infer',raw,{'Content-Type':'application/json','Authorization':'Bearer '+cfg['token']})
            reply=channel.getresponse();body=reply.read(2*1024*1024+1)
            if len(body)>2*1024*1024:raise RuntimeError('oversized_reply')
            print(json.dumps({'status':reply.status,'result':json.loads(body)}))
            raise SystemExit(0 if reply.status==200 else 1)
        finally:channel.close()
    if args.command=='install':
        if platform.node().split('.')[0].lower()=='carter':
            from install import install
            install();return
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import carter,shlex
        config=carter.host_config();carter.guard(config)
        command=shlex.join(['/usr/bin/python3','-B','/Users/'+config['user']+'/dotfiles/src/carter/backend/install.py'])
        raise SystemExit(subprocess.call(carter.ssh_args(config)+[command]))
    if args.command in ('dev','dev-api'):
        if not args.source:parser.error('--source points to the app carter directory')
        prior=None
        try:
            while True:
                manifest=(args.source/('manifest.json' if args.command=='dev-api' else 'release.json')).read_bytes()
                definition=json.loads(manifest);names=definition['files']
                if any(not isinstance(n,str) or Path(n).name!=n or not n.endswith(('.py','.swift') if args.command=='dev' else '.py') for n in names):raise RuntimeError('invalid source file')
                files={n:(args.source/n).read_bytes() for n in names}
                context=None
                if args.context_file:
                    if args.command!='dev' or definition.get('schema')!=2:raise RuntimeError('context requires ticket development')
                    if args.context_file.stat().st_mode & 0o077:raise RuntimeError('context file must be private')
                    context=json.loads(args.context_file.read_text())
                stamp=hashlib.sha256(json.dumps(context,sort_keys=True).encode()+manifest+b''.join(files[n] for n in sorted(files))).hexdigest()
                if stamp!=prior:
                    result=call({'action':'dev-api-sync' if args.command=='dev-api' else 'dev-sync','app':args.app,'manifest':definition,
                         'files':{n:base64.b64encode(v).decode() for n,v in files.items()},'ttl_seconds':args.ttl,**({'runtime_context':context} if context is not None else {})})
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
