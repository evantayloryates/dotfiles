#!/usr/bin/env python3
"""Fixed loopback worker: legacy stubs or explicit bounded job-ticket modules."""
import argparse
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
import uuid


def run(config):
    source=Path(config['source'])/'responses.py'
    lock=threading.RLock()
    state={'inflight':0,'revision':None,'respond':None,'active':None,'reload_error':False}
    sys.path.insert(0,str(source.parent))
    protocol=config.get('protocol',1)
    stub_only=config.get('stub_only',True)
    def reload_module():
        try:raw=source.read_bytes()
        except OSError:
            state['reload_error']=True
            if state['respond'] is None:raise
            return
        stamp=hashlib.sha256(raw).hexdigest()
        if config['environment']=='prod' and stamp!=config['expected_revision']:
            raise ValueError('immutable source changed')
        if config['environment']=='prod' or protocol==2:
            for name,expected in config.get('expected_files',{}).items():
                if hashlib.sha256((source.parent/name).read_bytes()).hexdigest()!=expected:raise ValueError('immutable source changed')
        if stamp==state['revision']:return
        scope={'__name__':'carter_response','__file__':str(source)}
        try:
            exec(compile(raw,str(source),'exec'),scope)
            if not callable(scope.get('respond')):raise ValueError('respond missing')
            if protocol==2:
                if not callable(scope.get('active_jobs')):raise ValueError('job activity hook missing')
                if callable(scope.get('configure')):scope['configure']({
                    'directory':str(Path(config['ready']).parent),'bundle':config['bundle'],
                    'app':config['app'],'environment':config['environment'],
                    **({'development':config['development']} if 'development' in config else {})})
        except Exception:
            state['reload_error']=True
            if state['respond'] is None:raise
            return
        state.update(respond=scope['respond'],active=scope.get('active_jobs'),revision=stamp,reload_error=False)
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
            jobs=state['active']() if state['active'] else []
            if type(jobs) is not list or len(jobs)>8 or len(set(jobs))!=len(jobs) or any(not isinstance(j,str) or not re.fullmatch(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}',j) for j in jobs):
                raise ValueError('job activity invalid')
            return {key:config[key] for key in ('app','bundle','version','environment','instance')}|{
                'protocol':protocol,'pid':os.getpid(),'inflight':state['inflight']+len(jobs),'active_jobs':jobs,
                'revision':state['revision'],'reload_error':state['reload_error'],'stub':stub_only}
        def do_GET(self):
            if self.path!='/health':return self.reply(404,{'error':'not_found'})
            with lock:
                reload_module()
                self.reply(200,self.info())
        def do_POST(self):
            if self.path!='/v1/transform':return self.reply(404,{'error':'not_found'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1024:raise ValueError()
                body=json.loads(self.rfile.read(size))
                if protocol==1:
                    if (type(body) is not dict or not set(body)<={'operation','request_id','delay_ms'} or
                        body.get('operation') not in ('thumbnail','analyze') or
                        not re.fullmatch(r'[a-zA-Z0-9-]{1,64}',body.get('request_id','')) or
                        type(body.get('delay_ms',0)) is not int or not 0<=body.get('delay_ms',0)<=2000):raise ValueError()
                elif (type(body) is not dict or set(body)!={'operation','request_id','job_id','ticket'} or
                    body['operation']!='dispatch' or not re.fullmatch(r'[a-zA-Z0-9-]{1,64}',body['request_id']) or
                    not re.fullmatch(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}',body['job_id']) or
                    not re.fullmatch(r'[A-Za-z0-9_-]{43}',body['ticket'])):raise ValueError()
            except (ValueError,TypeError,KeyError):return self.reply(400,{'error':'request_contract'})
            with lock:
                reload_module()
                responder=state['respond'];state['inflight']+=1
            try:
                time.sleep(body.get('delay_ms',0)/1000)
                result=responder(body)
                if type(result) is not dict:raise ValueError()
                if protocol==1 and result.get('stub') is not True:raise ValueError()
                if protocol==2 and (set(result)!={'accepted','job_id'} or type(result['accepted']) is not bool or result['job_id']!=body['job_id']):raise ValueError()
                result=dict(result,stub=stub_only)
                # No caller-controlled path, photo bytes or storage provider is exposed.
                result=dict(result,backend=self.info())
                self.reply(200,result)
            except Exception:self.reply(503,{'error':'worker_module_unavailable'})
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
