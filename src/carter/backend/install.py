#!/usr/bin/env python3
"""Opt-in Carter backend install. Preserves Plex, native CI signer and other jobs."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time

BASE=Path.home()/'Library/Application Support/carter-backend'
SOURCE=Path(__file__).resolve().parent
LABEL='com.taylor.carter-backend'


def write(path,data):
    if path.exists() and path.read_bytes()==data:return False
    temporary=path.with_name(path.name+'.next');temporary.write_bytes(data);temporary.chmod(0o600)
    os.replace(str(temporary),str(path));return True


def install():
    host=subprocess.run(['/usr/sbin/scutil','--get','LocalHostName'],capture_output=True,text=True,check=True).stdout.strip().lower()
    if host!='carter' or os.getuid()!=501:raise RuntimeError('Carter user required')
    BASE.mkdir(mode=0o700,parents=True,exist_ok=True);BASE.chmod(0o700)
    dest=BASE/'source';dest.mkdir(mode=0o700,exist_ok=True)
    changed=False
    for name in ('policy.py','manager.py','worker.py','source.py','service.py','control.py','install.py','development.py','development_worker.py'):
        changed=write(dest/name,(SOURCE/name).read_bytes()) or changed
    config=BASE/'config.json'
    if not config.exists():
        value={'root':str(BASE),'namespace':LABEL,'ci_config':str(Path.home()/'Library/Application Support/carter-ci/config.json'),
               'listen':['127.0.0.1'],'port':8443,'tailnet_ip':'100.86.45.87','poll_seconds':30,'principals':[]}
        write(config,json.dumps(value,indent=2).encode()+b'\n');changed=True
    value=json.loads(config.read_text())
    if value['root']!=str(BASE) or value['namespace']!=LABEL:raise RuntimeError('machine configuration mismatch')
    plist=Path.home()/'Library/LaunchAgents'/ (LABEL+'.plist')
    definition={'Label':LABEL,'ProgramArguments':['/usr/bin/python3','-B',str(dest/'service.py'),'--config',str(config)],
        'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':5,'Umask':63,
        'WorkingDirectory':str(BASE),'EnvironmentVariables':{'PATH':'/usr/bin:/bin:/usr/sbin:/sbin'},
        'StandardOutPath':str(BASE/'service.out.log'),'StandardErrorPath':str(BASE/'service.err.log')}
    changed=write(plist,plistlib.dumps(definition)) or changed
    target='gui/501/'+LABEL
    def loaded():return subprocess.run(['/bin/launchctl','print',target],capture_output=True).returncode==0
    if loaded() and changed:
        subprocess.run(['/bin/launchctl','bootout',target],capture_output=True,check=True)
        until=time.monotonic()+15
        while loaded() and time.monotonic()<until:time.sleep(.1)
        if loaded():raise RuntimeError('backend unload pending')
    if not loaded():
        until=time.monotonic()+15
        while True:
            result=subprocess.run(['/bin/launchctl','bootstrap','gui/501',str(plist)],capture_output=True)
            if result.returncode==0 or loaded():break
            if result.returncode!=5 or time.monotonic()>=until:raise RuntimeError('backend bootstrap failed')
            time.sleep(.1)
    print(json.dumps({'installed':True,'changed':changed,'label':LABEL,'listen':value['listen'],'port':value['port']}))


if __name__=='__main__':install()
