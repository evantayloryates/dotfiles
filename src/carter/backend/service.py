#!/usr/bin/env python3
"""Persistent Carter reconciler, same-user local admin and scoped private data API.

No network deployment endpoint. Executable production source comes only from
exact passing master CI. Tailscale encrypts private ingress; bearer credentials
are app/environment-scoped and only their hashes are stored on Carter.
"""
import argparse
import base64
import fcntl
import hashlib
import hmac
import http.server
import json
import os
from pathlib import Path
import re
import signal
import socket
import socketserver
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit

from manager import Manager,atomic
from development import Development
from policy import Denied,APP,DIGEST,demand,encode,identity,validate


def read_json(raw):
    def pairs(items):
        out={}
        for key,value in items:
            if key in out:raise ValueError('duplicate_key')
            out[key]=value
        return out
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite')))


class Service:
    def __init__(self,config,source=None):
        self.config=config;self.root=Path(config['root']);self.manager=Manager(self.root,config['namespace'])
        self.stop=threading.Event();self.last_error=None;self.observed=None;self.source=source
        self.development=Development(self.root,config['namespace'])
        self.poll_lock=threading.Lock()
    def poll(self):
        if not self.poll_lock.acquire(blocking=False):return
        try:
            source=self.source
            if source is None:
                from source import Source
                source=Source(self.config['ci_config']);self.source=source
            head=source.head()
            if head==self.observed:return
            sha,generation,proof,applications=source.approved()
            for manifest,files in applications:
                def approve():demand(source.head()==sha,'master_changed_during_prepare')
                self.manager.deploy(manifest,files,sha,generation,approve=approve)
            self.observed=sha;self.last_error=None
            atomic(self.root/'source-proof.json',encode({'source_sha':sha,'CI':proof,'apps':[m['app'] for m,_ in applications]}))
        except Exception as error:
            # No raw provider body, tokens or app response enters operational logs.
            self.last_error=str(error) if isinstance(error,Denied) else type(error).__name__
        finally:self.poll_lock.release()
    def principal(self,token):
        candidate=hashlib.sha256(token.encode()).hexdigest()
        matches=[p for p in self.config['principals'] if hmac.compare_digest(candidate,p['token_sha256'])]
        demand(len(matches)==1,'unauthorized')
        return matches[0]
    def public(self,principal,path,body=None):
        app,environment=principal['app'],principal['environment']
        if path=='/v1/status' and body is None:return self.manager.status(app,environment)
        if path=='/v1/reserve' and body is not None:
            demand(type(body) is dict and set(body) in ({'bundle','request_id','seconds'},{'bundle','request_id','seconds','phase'}),'reserve_fields')
            return self.manager.lease(principal['id'],app,environment,body['bundle'],body['request_id'],body['seconds'],phase=body.get('phase','serving'))
        management=re.fullmatch(r'/v1/lease/([a-f0-9]{32})/(renew|release|serving)',path)
        if management and body is not None:
            if management.group(2)=='serving':
                demand(body=={},'serving_fields')
                return self.manager.mark_serving(principal['id'],management.group(1),(app,environment))
            if management.group(2)=='release':
                demand(body=={},'release_fields')
                return self.manager.release(principal['id'],management.group(1),(app,environment))
            demand(type(body) is dict and set(body)=={'seconds'},'renew_fields')
            return self.manager.renew(principal['id'],management.group(1),(app,environment),body['seconds'])
        match=re.fullmatch(r'/v1/lease/([a-f0-9]{32})/transform',path)
        if match and body is not None:
            return self.manager.transform(principal['id'],match.group(1),body,scope=(app,environment))
        raise Denied('route_not_allowed')
    def admin(self,message):
        demand(type(message) is dict and message.get('action') in ('status','dev-sync','dev-stop','dev-call','poll','dev-api-sync','dev-api-status','dev-api-stop'),'admin_action')
        app=message.get('app','pics');demand(APP.fullmatch(app),'app')
        if message['action']=='dev-api-status':return self.development.status(app)
        if message['action']=='dev-api-stop':return self.development.stop(app)
        if message['action']=='dev-api-sync':
            demand(set(message)=={'action','app','manifest','files','ttl_seconds'},'dev_fields')
            return self.development.sync(app,message['manifest'],message['files'],message['ttl_seconds'])
        if message['action']=='status':return {'prod':self.manager.status(app,'prod'),'dev':self.manager.status(app,'dev'),'source_error':self.last_error}
        if message['action']=='dev-call':
            status=self.manager.status(app,'dev');demand(status['current'],'dev_unavailable')
            lease=self.manager.lease('local-dev-'+app,app,'dev',status['current'],uuid.uuid4().hex,30)
            return self.manager.transform('local-dev-'+app,lease['lease'],message['request'],scope=(app,'dev'))
        if message['action']=='poll':
            threading.Thread(target=self.poll,daemon=True).start();return {'scheduled':True}
        if message['action']=='dev-stop':
            with self.manager.lock,self.manager.db() as db:
                db.execute("UPDATE release SET retire_at=? WHERE app=? AND environment='dev'",(time.time(),app))
                db.execute("UPDATE lease SET expires=? WHERE app=? AND environment='dev'",(time.time(),app))
            self.manager.tick();return {'stopped':True}
        demand(set(message) in ({'action','app','manifest','files','ttl_seconds'},{'action','app','manifest','files','ttl_seconds','runtime_context'}),'dev_fields')
        manifest=validate(message['manifest']);demand(manifest['app']==app,'app_mismatch')
        demand(type(message['ttl_seconds']) is int and 1<=message['ttl_seconds']<=7200,'dev_expiry')
        files={name:base64.b64decode(value,validate=True) for name,value in message['files'].items()}
        demand(set(files)==set(manifest['files']) and all(len(raw)<=65536 for raw in files.values()),'dev_files')
        context=message.get('runtime_context')
        if context is not None:
            demand(manifest['schema']==2 and type(context) is dict and set(context)=={'origin','access_token'},'dev_context')
            origin=urlsplit(context.get('origin',''))
            demand(origin.scheme=='https' and re.fullmatch(r'[a-z0-9][a-z0-9.-]*\.ts\.net',origin.hostname or '') and
                   origin.username is None and origin.password is None and not origin.path and not origin.query and not origin.fragment and
                   isinstance(context.get('access_token'),str) and re.fullmatch(r'[A-Za-z0-9_-]{43}',context['access_token']),'dev_context')
            demand(origin.port is None or 1<=origin.port<=65535,'dev_context')
        if manifest['schema']==2:
            return self.manager.deploy(manifest,files,'dev',time.time_ns(),'dev',time.time()+message['ttl_seconds'],runtime_context=context)
        # Each app has one mutable dev session. Edits replace only its module,
        # never production artifacts, data paths, worker config or credentials.
        existing=self.manager.status(app,'dev')
        if existing['current']:
            row=next(r for r in self.manager.rows(app,'dev') if r['bundle']==existing['current'])
            demand(json.loads(row['manifest'])['schema']==1,'dev_protocol_change_requires_stop')
            source=self.root/'dev'/row['bundle']/'responses.py'
            compile(files['responses.py'],str(source),'exec')
            atomic(source,files['responses.py'])
            with self.manager.db() as db:
                db.execute("UPDATE release SET retire_at=? WHERE app=? AND environment='dev' AND bundle=?",
                           (time.time()+message['ttl_seconds'],app,row['bundle']))
            return self.manager.health(row)
        return self.manager.deploy(manifest,files,'dev',int(time.time()*1000),'dev',time.time()+message['ttl_seconds'])


def peer_uid(channel):
    import ctypes
    uid,gid=ctypes.c_uint(),ctypes.c_uint()
    demand(ctypes.CDLL(None).getpeereid(channel.fileno(),ctypes.byref(uid),ctypes.byref(gid))==0,'peer_uid')
    return uid.value


def run(config):
    os.umask(0o077)
    root=Path(config['root']);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=(root/'service.lock').open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise SystemExit(78)
    service=Service(config)
    service.manager.restore();service.development.restore()
    class Admin(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(30)
            try:
                demand(peer_uid(self.connection)==os.getuid(),'peer_denied')
                raw=self.rfile.readline(750001);demand(raw.endswith(b'\n') and len(raw)<=750000,'admin_size')
                result={'ok':True,'result':service.admin(read_json(raw))}
            except Exception as error:result={'ok':False,'error':str(error) if isinstance(error,Denied) else type(error).__name__}
            self.wfile.write(encode(result)+b'\n')
    path=root/'admin.sock'
    if path.exists():
        demand(path.is_socket() and path.stat().st_uid==os.getuid(),'admin_socket_owner');path.unlink()
    admin=socketserver.ThreadingUnixStreamServer(str(path),Admin);admin.daemon_threads=True;path.chmod(0o600)
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def setup(self):
            super().setup();self.connection.settimeout(6)
        def reply(self,status,value):
            raw=encode(value);self.send_response(status)
            self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(raw)));self.end_headers()
            try:self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):pass
        def action(self):
            try:
                header=self.headers.get('Authorization','');demand(header.startswith('Bearer '),'unauthorized')
                principal=service.principal(header[7:]);body=None
                if self.command=='POST':
                    demand(self.headers.get('Transfer-Encoding') is None and self.headers.get('Content-Type')=='application/json','json_required')
                    length=int(self.headers.get('Content-Length','0'));demand(0<length<=2048,'body_size')
                    body=read_json(self.rfile.read(length))
                self.reply(200,service.public(principal,self.path,body))
            except Denied as error:
                code=str(error);status=401 if code=='unauthorized' else 403 if code in ('lease_denied','route_not_allowed') else 503 if code in ('bundle_unavailable','worker_unready','stale_worker','stub_unavailable') else 400
                self.reply(status,{'error':code})
            except Exception:self.reply(503,{'error':'backend_unavailable'})
        do_GET=action;do_POST=action
    servers=[admin]
    for address in config['listen']:
        demand(address in ('127.0.0.1',config.get('tailnet_ip')),'listen_scope')
        servers.append(http.server.ThreadingHTTPServer((address,config['port']),Handler))
    for server in servers:threading.Thread(target=server.serve_forever,daemon=True).start()
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:service.stop.set())
    def poll():
        while not service.stop.is_set():
            service.poll();service.stop.wait(config.get('poll_seconds',30))
    threading.Thread(target=poll,daemon=True).start()
    try:
        while not service.stop.wait(1):
            service.manager.tick();service.development.tick()
            atomic(root/'status.json',encode({'pid':os.getpid(),'observed_source':service.observed,'source_error':service.last_error}))
    finally:
        for server in servers:server.shutdown();server.server_close()
        path.unlink(missing_ok=True)
        # Independent launchd workers intentionally survive controller shutdown.


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True)
    run(json.loads(parser.parse_args().config.read_text()))
