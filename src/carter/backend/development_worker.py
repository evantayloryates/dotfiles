#!/usr/bin/env python3
"""Single authenticated loopback POST endpoint; hot reload trusted app modules."""
import argparse
import hashlib
import hmac
import http.server
import importlib.util
import json
import os
from pathlib import Path
import signal
import threading
import time
import types
import sys

MAX_BODY=12*1024*1024


def run(config_path):
    from manager import atomic
    from policy import encode
    from service import read_json
    lock=threading.RLock();busy=threading.Lock();stop=threading.Event()
    state={'module':None,'revision':None,'reload_error':False,'cfg':None,'active':False}
    def reload():
        cfg=read_json(config_path.read_bytes());state['cfg']=cfg
        if state['revision']==cfg['revision']:return
        if state['active']:return
        try:
            source=Path(cfg['source']);files={n:(source/n).read_bytes() for n in cfg['files']}
            actual=hashlib.sha256(encode({n:hashlib.sha256(v).hexdigest() for n,v in files.items()})).hexdigest()
            if actual!=cfg['revision']:raise ValueError('source identity')
            name='carter_development_'+cfg['revision'];pkg=types.ModuleType(name);pkg.__path__=[str(source)];sys.modules[name]=pkg
            spec=importlib.util.spec_from_file_location(name+'.api',str(source/'api.py'))
            module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
            if not callable(getattr(module,'handle',None)):raise ValueError('handler missing')
            previous=state['revision'];state.update(module=module,revision=cfg['revision'],reload_error=False)
            if previous:
                for key in list(sys.modules):
                    if key.startswith('carter_development_'+previous):del sys.modules[key]
        except Exception:
            state['reload_error']=True
            if state['module'] is None:raise
    with lock:reload()
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def setup(self):super().setup();self.connection.settimeout(200)
        def reply(self,status,value):
            raw=encode(value);self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
            if status==429 and value.get('error')=='inference_busy':self.send_header('Retry-After','1')
            self.end_headers()
            try:self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):pass
        def do_GET(self):self.reply(404,{'error':'not_found'})
        def do_POST(self):
            with lock:
                reload();cfg=state['cfg']
                if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+cfg['token']):return self.reply(401,{'error':'unauthorized'})
                if cfg['expires']<=time.time():return self.reply(410,{'error':'development_expired'})
                if self.path!='/v1/infer':return self.reply(404,{'error':'not_found'})
            if not busy.acquire(False):return self.reply(429,{'error':'inference_busy'})
            try:
                with lock:state['active']=True;module=state['module'];revision=state['revision']
                if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type')!='application/json':return self.reply(400,{'error':'json_required'})
                try:size=int(self.headers.get('Content-Length','0'))
                except ValueError:return self.reply(400,{'error':'body_size'})
                if not 0<size<=MAX_BODY:return self.reply(413,{'error':'body_size'})
                raw=self.rfile.read(size)
                if len(raw)!=size:return self.reply(400,{'error':'incomplete_body'})
                try:value=read_json(raw)
                except (ValueError,UnicodeError):return self.reply(400,{'error':'invalid_json'})
                status,result=module.handle(value,context={"cancelled":stop})
                if type(status) is not int or type(result) is not dict:raise ValueError('handler contract')
                result=dict(result,backend={'app':cfg['app'],'environment':'dev','revision':revision,'pid':os.getpid()})
                self.reply(status,result)
            except Exception:self.reply(503,{'error':'inference_unavailable'})
            finally:
                with lock:state['active']=False
                busy.release()
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=False
    def ready():
        cfg=state['cfg'];atomic(cfg['ready'],encode({'pid':os.getpid(),'port':server.server_port,'session':cfg['session'],
            'revision':state['revision'],'reload_error':state['reload_error']}))
    ready();thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:stop.set())
    try:
        while not stop.wait(.4):
            with lock:reload();ready()
    finally:server.shutdown();server.server_close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);run(p.parse_args().config)
