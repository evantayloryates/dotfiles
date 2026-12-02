"""Carter-owned immutable stub bundles, independent launchd jobs and leases."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import plistlib
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

from policy import APP,DIGEST,Denied,demand,digest,encode,identity,retirement,validate


def atomic(path,data):
    path=Path(path);temporary=path.with_name(path.name+'.'+uuid.uuid4().hex)
    with temporary.open('xb') as handle:
        temporary.chmod(0o600);handle.write(data);handle.flush();os.fsync(handle.fileno())
    os.replace(str(temporary),str(path))


class Manager:
    def __init__(self,root,namespace='com.taylor.carter-backend',clock=time.time):
        self.root=Path(root).resolve();self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.root.chmod(0o700)
        demand(namespace=='com.taylor.carter-backend' or re.fullmatch(r'com\.taylor\.carter-backend-test\.[a-f0-9]{8}',namespace),'namespace')
        self.namespace=namespace;self.clock=clock;self.lock=threading.RLock();self.inflight={}
        for name in ('artifacts','instances','dev','logs'):(self.root/name).mkdir(mode=0o700,exist_ok=True)
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS release(app TEXT,environment TEXT,bundle TEXT,version TEXT,source_sha TEXT,
              generation INTEGER,manifest TEXT,state TEXT,retire_at REAL,instance TEXT,PRIMARY KEY(app,environment,bundle));
            CREATE TABLE IF NOT EXISTS current(app TEXT,environment TEXT,bundle TEXT,generation INTEGER,
              PRIMARY KEY(app,environment));
            CREATE TABLE IF NOT EXISTS lease(id TEXT PRIMARY KEY,principal TEXT,app TEXT,environment TEXT,
              bundle TEXT,expires REAL,request_id TEXT,payload_sha TEXT,UNIQUE(principal,request_id));
            CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS serving(app TEXT,environment TEXT,bundle TEXT,generation INTEGER,PRIMARY KEY(app,environment));
            ''')
    def db(self):
        db=sqlite3.connect(str(self.root/'journal.sqlite'),timeout=5)
        db.row_factory=sqlite3.Row;db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=FULL')
        return DB(db)
    def rows(self,app=None,env=None):
        with self.db() as db:
            return [dict(r) for r in db.execute('SELECT * FROM release WHERE (? IS NULL OR app=?) AND (? IS NULL OR environment=?)',
                                               (app,app,env,env))]
    def label(self,row):
        demand(APP.fullmatch(row['app']) and row['environment'] in ('prod','dev') and DIGEST.fullmatch(row['bundle']),'job_identity')
        return self.namespace+'.'+row['app']+'.'+row['environment']+'.'+row['bundle'][:32]
    def directory(self,row):return self.root/'instances'/self.label(row)
    def job(self,row,operation):
        label=self.label(row);target='gui/%d/%s'%(os.getuid(),label)
        if operation=='bootstrap':args=['/bin/launchctl','bootstrap','gui/%d'%os.getuid(),str(self.directory(row)/'worker.plist')]
        elif operation=='kill':args=['/bin/launchctl','kill','SIGKILL',target]
        else:
            demand(operation in ('print','bootout'),'launch_operation');args=['/bin/launchctl',operation,target]
        result=subprocess.run(args,capture_output=True,text=True,timeout=8)
        if operation=='bootstrap' and result.returncode:
            # Wait for launchd's asynchronous removal; never touch other labels.
            until=time.monotonic()+10
            while result.returncode==5 and time.monotonic()<until and self.job(row,'print').returncode:
                time.sleep(.1);result=subprocess.run(args,capture_output=True,text=True,timeout=8)
        return result
    def pid(self,row):
        result=self.job(row,'print')
        match=re.search(r'\bpid = (\d+)',result.stdout)
        return int(match.group(1)) if result.returncode==0 and match else None
    def health(self,row):
        ready=json.loads((self.directory(row)/'ready.json').read_text())
        demand(ready['pid']==self.pid(row) and ready['instance']==row['instance'],'stale_worker')
        connection=http.client.HTTPConnection('127.0.0.1',ready['port'],timeout=.7)
        try:
            connection.request('GET','/health');response=connection.getresponse();body=response.read(8193)
            demand(response.status==200 and len(body)<=8192,'worker_unready');value=json.loads(body)
        finally:connection.close()
        demand(all(value.get(key)==row[key] for key in ('app','environment','bundle','version','instance')) and
               value.get('pid')==ready['pid'] and value.get('protocol')==json.loads(row['manifest'])['protocol'],'worker_identity')
        return dict(value,port=ready['port'])
    def start(self,row):
        directory=self.directory(row);directory.mkdir(mode=0o700,exist_ok=True)
        manifest=json.loads(row['manifest'])
        source=self.root/('dev' if row['environment']=='dev' else 'artifacts')/row['bundle']
        if row['environment']=='prod' or manifest['schema']==2:
            files={name:(source/name).read_bytes() for name in manifest['files']}
            demand(identity(manifest,files)==row['bundle'],'artifact_corrupt')
        config={key:row[key] for key in ('app','environment','bundle','version','instance')}
        config.update(source=str(source),port=0,ready=str(directory/'ready.json'),
                      expected_revision=digest((source/'responses.py').read_bytes()),
                      protocol=manifest['protocol'],stub_only=manifest['stub_only'],
                      expected_files={name:digest((source/name).read_bytes()) for name in manifest['files']})
        if row['environment']=='dev' and manifest['schema']==2:
            context=source/'runtime-context.json'
            if context.exists():config['development']=json.loads(context.read_text())
        atomic(directory/'config.json',encode(config))
        label=self.label(row)
        definition={'Label':label,'ProgramArguments':[sys.executable,'-B',str(Path(__file__).with_name('worker.py')),
            '--config',str(directory/'config.json')],'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':2,
            'Umask':63,'WorkingDirectory':str(source),
            'EnvironmentVariables':{'PATH':'/usr/bin:/bin:/usr/sbin:/sbin'},
            'StandardOutPath':str(self.root/'logs'/(label+'.out')),'StandardErrorPath':str(self.root/'logs'/(label+'.err'))}
        atomic(directory/'worker.plist',plistlib.dumps(definition))
        if self.job(row,'print').returncode:
            demand(self.job(row,'bootstrap').returncode==0,'worker_bootstrap')
        until=time.monotonic()+(45 if manifest['schema']==2 else 15)
        while time.monotonic()<until:
            try:return self.health(row)
            except (OSError,ValueError,KeyError,Denied,http.client.HTTPException):time.sleep(.1)
        raise Denied('worker_readiness_timeout')
    def deploy(self,manifest,files,source_sha,generation,environment='prod',expires=None,approve=None,runtime_context=None):
        manifest=validate(manifest);bundle=identity(manifest,files);app=manifest['app']
        demand(self.namespace!='com.taylor.carter-backend' or environment=='dev' or callable(approve),'approval_required')
        demand(environment in ('prod','dev') and type(generation) is int and generation>0,'deployment_identity')
        with self.lock:
            rows=self.rows(app,environment)
            if runtime_context is not None:
                demand(environment=='dev' and manifest['schema']==2,'dev_context_scope')
                context_path=self.root/'dev'/bundle/'runtime-context.json'
                if not context_path.exists() or json.loads(context_path.read_text())!=runtime_context:
                    matching=next((r for r in rows if r['bundle']==bundle),None)
                    demand(not matching or self.job(matching,'print').returncode!=0,'dev_context_requires_stop')
                elif context_path.exists():runtime_context=None
            with self.db() as db:
                current=db.execute('SELECT * FROM current WHERE app=? AND environment=?',(app,environment)).fetchone()
            demand(not current or generation>=current['generation'],'stale_generation')
            if environment=='prod':
                demand(not any(r['version']==manifest['version'] and r['bundle']!=bundle for r in rows),'immutable_version_changed')
            for retained in manifest['rollout']['retain_versions']:
                demand(retained==manifest['version'] or any(r['version']==retained and r['state']!='failed' for r in rows),'retained_version_unavailable')
            # Syntax validation cannot execute imports or app code.
            for name,raw in files.items():
                if name.endswith('.py'):compile(raw,name,'exec')
            old=next((r for r in rows if r['bundle']==bundle),None)
            if current and current['bundle']==bundle and old and json.loads(old['manifest'])==manifest and runtime_context is None:
                with self.db() as db:
                    db.execute('UPDATE current SET generation=? WHERE app=? AND environment=?',(generation,app,environment))
                    if environment=='dev':db.execute('UPDATE release SET retire_at=? WHERE app=? AND environment=? AND bundle=?',(expires,app,environment,bundle))
                return self.health(old)
            running=[r for r in self.rows() if self.job(r,'print').returncode==0]
            demand(old and self.job(old,'print').returncode==0 or
                   (len([r for r in running if r['app']==app and r['environment']==environment])<manifest['rollout']['max_running'] and
                    len(running)<8),'capacity_busy')
            source=self.root/('dev' if environment=='dev' else 'artifacts')/bundle
            source.mkdir(mode=0o700,exist_ok=True)
            if runtime_context is not None:atomic(source/'runtime-context.json',encode(runtime_context))
            for name,raw in files.items():
                path=source/name
                if (environment=='prod' or manifest['schema']==2) and path.exists():demand(path.read_bytes()==raw,'artifact_corrupt')
                else:atomic(path,raw)
            row=dict(app=app,environment=environment,bundle=bundle,version=manifest['version'],source_sha=source_sha,
                     generation=generation,manifest=encode(manifest).decode(),state=old['state'] if old and old['state'] in ('active','draining') else 'prepared',retire_at=old['retire_at'] if old else None,
                     instance=old['instance'] if old else uuid.uuid4().hex)
            if not current or current['bundle']!=bundle:
                with self.db() as db:
                    db.execute('INSERT OR REPLACE INTO release VALUES (?,?,?,?,?,?,?,?,?,?)',tuple(row.values()))
        try:
            ready=self.start(row)
            for kept in rows:
                if kept['version'] in manifest['rollout']['retain_versions'] and kept['bundle']!=bundle:
                    if self.job(kept,'print').returncode:
                        demand(len([r for r in self.rows() if self.job(r,'print').returncode==0])<8,'capacity_busy')
                    self.start(kept)
            if approve:approve()
        except Exception:
            # A failed candidate cannot replace current or corrupt a policy-only
            # update to the current bundle when master advances during preparation.
            with self.lock,self.db() as db:
                active=db.execute('SELECT bundle FROM current WHERE app=? AND environment=?',(app,environment)).fetchone()
                if not active or active['bundle']!=bundle:
                    self.job(row,'bootout')
                    db.execute('UPDATE release SET state=? WHERE app=? AND environment=? AND bundle=?',('failed',app,environment,bundle))
            raise
        try:
            with self.lock,self.db() as db:
                latest=db.execute('SELECT * FROM current WHERE app=? AND environment=?',(app,environment)).fetchone()
                demand(not latest or latest['generation']<=generation,'superseded_candidate')
                eligible=[r for r in self.rows(app,environment) if r['state'] in ('active','draining') or r['bundle']==bundle or r['version'] in manifest['rollout']['retain_versions']]
                deadlines=retirement(manifest['version'],eligible,manifest['rollout'],self.clock())
                db.execute('INSERT OR REPLACE INTO release VALUES (?,?,?,?,?,?,?,?,?,?)',tuple(row.values()))
                for r in eligible:
                    deadline=expires if environment=='dev' and r['bundle']==bundle else deadlines[r['version']]
                    if environment=='dev' and r['bundle']!=bundle:deadline=self.clock()
                    db.execute('UPDATE release SET state=?,retire_at=? WHERE app=? AND environment=? AND bundle=?',
                               ('active' if r['bundle']==bundle else 'draining',deadline,app,environment,r['bundle']))
                db.execute('INSERT OR REPLACE INTO current VALUES (?,?,?,?)',(app,environment,bundle,generation))
        except Exception:
            with self.lock,self.db() as db:
                active=db.execute('SELECT bundle FROM current WHERE app=? AND environment=?',(app,environment)).fetchone()
                if not active or active['bundle']!=bundle:
                    self.job(row,'bootout')
                    db.execute('UPDATE release SET state=? WHERE app=? AND environment=? AND bundle=?',('failed',app,environment,bundle))
            raise
        return ready
    def lease(self,principal,app,environment,bundle,request_id,seconds=120,phase='serving'):
        demand(APP.fullmatch(app) and environment in ('prod','dev') and DIGEST.fullmatch(bundle),'lease_identity')
        demand(isinstance(request_id,str) and re.fullmatch(r'[a-zA-Z0-9-]{1,64}',request_id),'lease_request_id')
        demand(type(seconds) is int and 1<=seconds<=120,'lease_ttl')
        demand(phase in ('candidate','serving'),'consumer_phase')
        now=self.clock()
        with self.db() as db:
            last=db.execute("SELECT value FROM metadata WHERE key='clock'").fetchone()
            demand(not last or now>=float(last[0]),'clock_backwards')
        payload=digest(encode([app,environment,bundle,seconds,phase]))
        with self.lock,self.db() as db:
            old=db.execute('SELECT * FROM lease WHERE principal=? AND request_id=?',(principal,request_id)).fetchone()
            if old:
                demand(old['payload_sha']==payload,'request_id_reused')
                demand(old['expires']>now,'lease_expired')
                return {'lease':old['id'],'expires':old['expires'],'bundle':bundle}
            row=db.execute('SELECT * FROM release WHERE app=? AND environment=? AND bundle=?',(app,environment,bundle)).fetchone()
            serving=db.execute('SELECT bundle FROM serving WHERE app=? AND environment=?',(app,environment)).fetchone()
            demand(row and row['state'] in ('active','draining') and
                   (row['retire_at'] is None or row['retire_at']>now or serving and serving['bundle']==bundle),'bundle_unavailable')
            self.health(dict(row))
            expiry=min(now+seconds,row["retire_at"]) if environment=="dev" and row["retire_at"] is not None else now+seconds
            identifier=uuid.uuid4().hex
            db.execute('INSERT INTO lease VALUES (?,?,?,?,?,?,?,?)',(identifier,principal,app,environment,bundle,expiry,request_id,payload))
            if phase=='serving':
                previous=db.execute('SELECT generation FROM serving WHERE app=? AND environment=?',(app,environment)).fetchone()
                if not previous or previous['generation']<=row['generation']:
                    db.execute('INSERT OR REPLACE INTO serving VALUES (?,?,?,?)',(app,environment,bundle,row['generation']))
            return {'lease':identifier,'expires':expiry,'bundle':bundle}
    def renew(self,principal,lease_id,scope,seconds=120):
        demand(type(seconds) is int and 1<=seconds<=120,'lease_ttl')
        now=self.clock()
        with self.lock,self.db() as db:
            last=db.execute("SELECT value FROM metadata WHERE key='clock'").fetchone()
            demand(not last or now>=float(last[0]),'clock_backwards')
            lease=db.execute('SELECT * FROM lease WHERE id=?',(lease_id,)).fetchone()
            demand(lease and lease['principal']==principal and lease['expires']>now and
                   (lease['app'],lease['environment'])==scope,'lease_denied')
            row=db.execute('SELECT state,retire_at FROM release WHERE app=? AND environment=? AND bundle=?',
                           (*scope,lease['bundle'])).fetchone()
            demand(row and row['state'] in ('active','draining'),'bundle_unavailable')
            # Only a live, previously admitted consumer may continue past the
            # new-admission cutoff. A stopped/expired lease cannot resurrect it.
            expiry=now+seconds
            if scope[1]=='dev' and row['retire_at'] is not None:expiry=min(expiry,row['retire_at'])
            demand(expiry>now,'bundle_unavailable')
            db.execute('UPDATE lease SET expires=? WHERE id=?',(expiry,lease_id))
            return {'lease':lease_id,'bundle':lease['bundle'],'expires':expiry}
    def mark_serving(self,principal,lease_id,scope):
        with self.lock,self.db() as db:
            previous=db.execute("SELECT value FROM metadata WHERE key='clock'").fetchone()
            demand(not previous or self.clock()>=float(previous[0]),'clock_backwards')
            lease=db.execute('SELECT * FROM lease WHERE id=?',(lease_id,)).fetchone()
            demand(lease and lease['principal']==principal and lease['expires']>self.clock() and
                   (lease['app'],lease['environment'])==scope,'lease_denied')
            row=db.execute('SELECT generation,state FROM release WHERE app=? AND environment=? AND bundle=?',
                           (*scope,lease['bundle'])).fetchone()
            demand(row and row['state'] in ('active','draining'),'bundle_unavailable')
            old=db.execute('SELECT generation FROM serving WHERE app=? AND environment=?',scope).fetchone()
            demand(not old or row['generation']>=old['generation'],'stale_serving_signal')
            db.execute('INSERT OR REPLACE INTO serving VALUES (?,?,?,?)',(*scope,lease['bundle'],row['generation']))
            return {'serving':True,'bundle':lease['bundle']}
    def release(self,principal,lease_id,scope):
        with self.lock,self.db() as db:
            row=db.execute('SELECT * FROM lease WHERE id=?',(lease_id,)).fetchone()
            demand(row and row['principal']==principal and (row['app'],row['environment'])==scope,'lease_denied')
            db.execute('UPDATE lease SET expires=MIN(expires,?) WHERE id=?',(self.clock(),lease_id))
            return {'released':True}
    def transform(self,principal,lease_id,body,scope=None):
        with self.lock,self.db() as db:
            last=db.execute("SELECT value FROM metadata WHERE key='clock'").fetchone()
            demand(not last or self.clock()>=float(last[0]),'clock_backwards')
            lease=db.execute('SELECT * FROM lease WHERE id=?',(lease_id,)).fetchone()
            demand(lease and lease['principal']==principal and lease['expires']>self.clock() and
                   (scope is None or (lease['app'],lease['environment'])==scope),'lease_denied')
            row=db.execute('SELECT * FROM release WHERE app=? AND environment=? AND bundle=?',
                           (lease['app'],lease['environment'],lease['bundle'])).fetchone()
            demand(row and row['state'] in ('active','draining'),'bundle_unavailable')
            row=dict(row);health=self.health(row);key=(row['app'],row['environment'],row['bundle'])
            self.inflight[key]=self.inflight.get(key,0)+1
        connection=http.client.HTTPConnection('127.0.0.1',health['port'],timeout=5)
        try:
            raw=encode(body);demand(len(raw)<=1024,'request_too_large')
            connection.request('POST','/v1/transform',raw,{'Content-Type':'application/json'})
            response=connection.getresponse();data=response.read(8193)
            demand(len(data)<=8192,'response_too_large');value=json.loads(data)
            demand(response.status==200 and value.get('backend',{}).get('bundle')==row['bundle'] and
                   value.get('stub') is json.loads(row['manifest'])['stub_only'],'stub_unavailable')
            return value
        finally:
            connection.close()
            with self.lock:self.inflight[key]-=1
    def tick(self):
        with self.lock,self.db() as db:
            now=self.clock();previous=db.execute("SELECT value FROM metadata WHERE key='clock'").fetchone()
            if previous and float(previous[0])>now:return {'clock_backwards':True}
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('clock',?)",(str(now),))
            for row in self.rows():
                if row['state'] not in ('active','draining') or row['retire_at'] is None or row['retire_at']>now:continue
                key=(row['app'],row['environment'],row['bundle'])
                served=db.execute('SELECT bundle FROM serving WHERE app=? AND environment=?',(row['app'],row['environment'])).fetchone()
                if row['environment']=='prod' and served and served['bundle']==row['bundle']:continue
                live=db.execute('SELECT count(*) FROM lease WHERE app=? AND environment=? AND bundle=? AND expires>?',(*key,now)).fetchone()[0]
                if live or self.inflight.get(key,0):continue
                try:
                    if self.health(row)['inflight']:continue
                except Exception:
                    # If launchd is still running but health is unknown, never
                    # infer the absence of work; admission may stay capacity-busy.
                    if self.job(row,'print').returncode==0:continue
                self.job(row,'bootout')
                db.execute('UPDATE release SET state=? WHERE app=? AND environment=? AND bundle=?',('stopped',*key))
                db.execute('DELETE FROM current WHERE app=? AND environment=? AND bundle=?',key)
            return {'clock_backwards':False}
    def restore(self):
        # Independent launchd workers are adopted by verified identity. No duplicate
        # process and no network fetch are needed for cached ready/current bundles.
        for row in self.rows():
            if row['state']=='prepared':
                # Interrupted preparation never grants serving authority. A new
                # exact CI poll can prepare it again; leave its artifact intact.
                self.job(row,'bootout')
                continue
            if row['state'] in ('active','draining'):
                with self.db() as db:
                    served=db.execute('SELECT bundle FROM serving WHERE app=? AND environment=?',(row['app'],row['environment'])).fetchone()
                    leased=db.execute('SELECT count(*) FROM lease WHERE app=? AND environment=? AND bundle=? AND expires>?',
                        (row['app'],row['environment'],row['bundle'],self.clock())).fetchone()[0]
                protected=leased or row['environment']=='prod' and served and served['bundle']==row['bundle']
                if row['retire_at'] is not None and row['retire_at']<=self.clock() and not protected:continue
                try:self.start(row)
                except Exception:
                    # One corrupt/unready cached version must not prevent the
                    # controller or unrelated healthy capabilities from returning.
                    continue
    def status(self,app,environment):
        demand(APP.fullmatch(app) and environment in ('prod','dev'),'status_scope')
        with self.db() as db:current=db.execute('SELECT bundle FROM current WHERE app=? AND environment=?',(app,environment)).fetchone()
        values=[]
        for row in self.rows(app,environment):
            value={k:row[k] for k in ('bundle','version','state','retire_at','source_sha','generation')}
            try:value.update(pid=self.health(row)['pid'],ready=True)
            except Exception:value.update(ready=False)
            with self.db() as db:
                live=db.execute('SELECT count(*) AS count,MAX(expires) AS until FROM lease WHERE app=? AND environment=? AND bundle=? AND expires>?',
                    (app,environment,row['bundle'],self.clock())).fetchone()
            value.update(active_leases=live['count'],lease_until=live['until'],
                         active_requests=self.inflight.get((app,environment,row['bundle']),0))
            values.append(value)
        with self.db() as db:served=db.execute('SELECT bundle FROM serving WHERE app=? AND environment=?',(app,environment)).fetchone()
        return {'app':app,'environment':environment,'observed_at':self.clock(),'current':current['bundle'] if current else None,'serving':served['bundle'] if served else None,'releases':values}


class DB:
    def __init__(self,connection):self.connection=connection
    def __enter__(self):return self.connection
    def __exit__(self,kind,value,trace):
        try:
            if kind is None:self.connection.commit()
            else:self.connection.rollback()
        finally:self.connection.close()
