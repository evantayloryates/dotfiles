#!/usr/bin/env python3
"""Fixed loopback-only protocol worker. App payloads are trusted stub modules."""
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import threading
import time
import uuid


def run(config):
    source=Path(config['source'])/'responses.py'
    lock=threading.RLock()
    state={'inflight':0,'revision':None,'respond':None,'reload_error':False}
    def reload_module():
        try:raw=source.read_bytes()
        except OSError:
            state['reload_error']=True
            if state['respond'] is None:raise
            return
        stamp=hashlib.sha256(raw).hexdigest()
        if config['environment']=='prod' and stamp!=config['expected_revision']:
            raise ValueError('immutable source changed')
        if stamp==state['revision']:return
        scope={'__name__':'carter_stub_response','__file__':str(source)}
        try:
            exec(compile(raw,str(source),'exec'),scope)
            if not callable(scope.get('respond')):raise ValueError('respond missing')
        except Exception:
            state['reload_error']=True
            if state['respond'] is None:raise
            return
        state.update(respond=scope['respond'],revision=stamp,reload_error=False)
    reload_module()
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def reply(self,status,body):
            raw=json.dumps(body,separators=(',',':'),allow_nan=False).encode()
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)))
            self.end_headers()
            try:self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError):pass
        def info(self):
            return {key:config[key] for key in ('app','bundle','version','environment','instance')}|{
                'protocol':1,'pid':os.getpid(),'inflight':state['inflight'],
                'revision':state['revision'],'reload_error':state['reload_error'],'stub':True}
        def do_GET(self):
            if self.path!='/health':return self.reply(404,{'error':'not_found'})
            with lock:
                if config['environment']=='dev':reload_module()
                self.reply(200,self.info())
        def do_POST(self):
            if self.path!='/v1/transform':return self.reply(404,{'error':'not_found'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1024:raise ValueError()
                body=json.loads(self.rfile.read(size))
                if (type(body) is not dict or not set(body)<={'operation','request_id','delay_ms'} or
                    body.get('operation') not in ('thumbnail','analyze') or
                    not re.fullmatch(r'[a-zA-Z0-9-]{1,64}',body.get('request_id','')) or
                    type(body.get('delay_ms',0)) is not int or not 0<=body.get('delay_ms',0)<=2000):raise ValueError()
            except (ValueError,TypeError):return self.reply(400,{'error':'stub_request_only'})
            with lock:
                if config['environment']=='dev':reload_module()
                responder=state['respond'];state['inflight']+=1
            try:
                time.sleep(body.get('delay_ms',0)/1000)
                result=responder(body)
                if type(result) is not dict or result.get('stub') is not True:raise ValueError()
                # No caller-controlled path, photo bytes or storage provider is exposed.
                result=dict(result,backend=self.info())
                self.reply(200,result)
            except Exception:self.reply(503,{'error':'stub_module_unavailable'})
            finally:
                with lock:state['inflight']-=1
    server=http.server.ThreadingHTTPServer(('127.0.0.1',config['port']),Handler)
    server.daemon_threads=True
    ready=Path(config['ready'])
    temporary=ready.with_suffix('.next')
    temporary.write_text(json.dumps({'port':server.server_port,'pid':os.getpid(),'instance':config['instance']}))
    temporary.chmod(0o600);os.replace(str(temporary),str(ready))
    server.serve_forever(poll_interval=.2)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True)
    run(json.loads(parser.parse_args().config.read_text()))
