"""Expiring, app-owned development HTTP modules under Carter's existing controller."""
import base64
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import subprocess
import sys
import time
import uuid

from manager import atomic
from policy import APP,Denied,demand,encode


class Development:
    def __init__(self,root,namespace):
        self.root=Path(root)/'development';self.root.mkdir(mode=0o700,exist_ok=True)
        demand(namespace=='com.taylor.carter-backend' or re.fullmatch(r'com\.taylor\.carter-backend-test\.[a-f0-9]{8}',namespace),'namespace')
        self.namespace=namespace
    def directory(self,app):
        demand(isinstance(app,str) and APP.fullmatch(app),'app');return self.root/app
    def label(self,app):return self.namespace+'.'+app+'.dev-api'
    def job(self,app,action):
        demand(action in ('print','bootout','bootstrap'),'launch_operation')
        args=['/bin/launchctl',action]
        args+=['gui/%d'%os.getuid(),str(self.directory(app)/'worker.plist')] if action=='bootstrap' else ['gui/%d/'%os.getuid()+self.label(app)]
        return subprocess.run(args,capture_output=True,text=True,timeout=8)
    def pid(self,app):
        r=self.job(app,'print');m=re.search(r'\bpid = (\d+)',r.stdout)
        return int(m.group(1)) if r.returncode==0 and m else None
    def status(self,app):
        p=self.directory(app);pid=self.pid(app);value={'running':False,'app':app,'environment':'dev','pid':pid}
        if not (p/'config.json').exists():return value
        cfg=json.loads((p/'config.json').read_text());value.update(expires=cfg['expires'],desired_revision=cfg['revision'])
        try:
            ready=json.loads((p/'ready.json').read_text())
            if ready['pid']==pid and ready['session']==cfg['session']:
                value.update(running=cfg['expires']>time.time(),url='http://127.0.0.1:%d/v1/infer'%ready['port'],
                             revision=ready['revision'],reload_error=ready['reload_error'],http_concurrency=cfg.get('http_concurrency',1),
                             active_http=ready.get('active_http',0),app_metrics=ready.get('app_metrics'))
        except (OSError,ValueError,KeyError):pass
        return value
    def sync(self,app,manifest,encoded,ttl):
        demand(type(manifest) is dict and set(manifest) in ({'schema','app','entrypoint','files'},{'schema','app','entrypoint','files','http_concurrency'}) and
               manifest['schema']==1 and manifest['app']==app and manifest['entrypoint']=='api.py','development_manifest')
        http_concurrency=manifest.get('http_concurrency',1)
        demand(type(http_concurrency) is int and 1<=http_concurrency<=16,'development_concurrency')
        names=manifest['files'];demand(type(names) is list and 1<=len(names)<=8 and len(names)==len(set(names)) and
              'api.py' in names and all(isinstance(n,str) and re.fullmatch(r'[a-z][a-z0-9_]*\.py',n) for n in names),'development_files')
        demand(type(encoded) is dict and set(encoded)==set(names) and type(ttl) is int and 1<=ttl<=7200,'development_request')
        files={n:base64.b64decode(v,validate=True) for n,v in encoded.items()}
        demand(all(len(v)<=65536 for v in files.values()) and sum(map(len,files.values()))<=65536,'development_size')
        for name,raw in files.items():compile(raw,name,'exec')
        revision=hashlib.sha256(encode({n:hashlib.sha256(v).hexdigest() for n,v in files.items()})).hexdigest()
        p=self.directory(app);p.mkdir(mode=0o700,exist_ok=True);source=p/'sources'/revision;source.mkdir(mode=0o700,parents=True,exist_ok=True)
        for name,raw in files.items():
            if (source/name).exists():demand((source/name).read_bytes()==raw,'development_source_changed')
            else:atomic(source/name,raw)
        old=json.loads((p/'config.json').read_text()) if (p/'config.json').exists() else None
        reuse=old if old and old['expires']>time.time() else None
        cfg={'app':app,'environment':'dev','source':str(source),'revision':revision,'files':names,
             'expires':time.time()+ttl,'session':reuse['session'] if reuse else uuid.uuid4().hex,
             'http_concurrency':http_concurrency,'token':reuse['token'] if reuse else secrets.token_urlsafe(32),'ready':str(p/'ready.json')}
        atomic(p/'config.json',encode(cfg))
        definition={'Label':self.label(app),'ProgramArguments':[sys.executable,'-B',str(Path(__file__).with_name('development_worker.py')),'--config',str(p/'config.json')],
            'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':3,'Umask':63,'WorkingDirectory':str(p),
            'EnvironmentVariables':{'HOME':str(Path.home()),'PATH':'/Users/taylor/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin'},
            'StandardOutPath':'/dev/null','StandardErrorPath':str(p/'worker.err')}
        atomic(p/'worker.plist',plistlib.dumps(definition))
        if self.job(app,'print').returncode:
            end=time.monotonic()+10
            while True:
                r=self.job(app,'bootstrap')
                if r.returncode==0:break
                if r.returncode!=5 or time.monotonic()>=end:raise Denied('development_bootstrap')
                time.sleep(.1)
        end=time.monotonic()+10
        while time.monotonic()<end:
            value=self.status(app)
            if value.get('revision')==revision or value.get('reload_error'):return value
            time.sleep(.1)
        raise Denied('development_unready')
    def stop(self,app):
        p=self.directory(app)
        if (p/'config.json').exists():
            cfg=json.loads((p/'config.json').read_text());cfg['expires']=0;atomic(p/'config.json',encode(cfg))
        self.job(app,'bootout');return {'stopped':True}
    def tick(self):
        for p in self.root.iterdir():
            if p.is_dir() and (p/'config.json').exists():
                if json.loads((p/'config.json').read_text())['expires']<=time.time() and self.pid(p.name):self.stop(p.name)
    def restore(self):
        for p in self.root.iterdir():
            if p.is_dir() and (p/'config.json').exists() and (p/'worker.plist').exists():
                if json.loads((p/'config.json').read_text())['expires']>time.time() and self.job(p.name,'print').returncode:self.job(p.name,'bootstrap')
