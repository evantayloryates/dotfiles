"""Real launchd/HTTP lifecycle checks, only inside a task-owned namespace."""
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
import uuid

from manager import Manager
from policy import Denied,identity
from test_policy import manifest


def payload(message='A'):
    return {'responses.py':('def respond(r): return {"stub":True,"message":'+repr(message)+'}\n').encode()}


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='carter-backend-test-'));self.now=[1000.0]
        self.m=Manager(self.root,'com.taylor.carter-backend-test.'+uuid.uuid4().hex[:8],clock=lambda:self.now[0])
        self.gen=0
    def tearDown(self):
        for row in self.m.rows():self.m.job(row,'bootout')
        end=time.monotonic()+10
        while time.monotonic()<end and any(self.m.job(r,'print').returncode==0 for r in self.m.rows()):time.sleep(.1)
        self.assertTrue(all(self.m.job(r,'print').returncode!=0 for r in self.m.rows()))
        shutil.rmtree(self.root)
    def deploy(self,v='0.1.0',message='A',env='prod',expires=None,**overrides):
        self.gen+=1
        return self.m.deploy(manifest(v,**overrides),payload(message),'a'*40,self.gen,env,expires)
    def lease(self,bundle,**kwargs):return self.m.lease('test-consumer','pics','prod',bundle,uuid.uuid4().hex,**kwargs)['lease']
    def transform(self,lease,delay=0):return self.m.transform('test-consumer',lease,{'operation':'thumbnail','request_id':uuid.uuid4().hex,'delay_ms':delay})

    def test_first_deploy_and_duplicate_adopt_same_worker(self):
        a=self.deploy();again=self.deploy()
        self.assertEqual(a['pid'],again['pid'])
        self.assertEqual(self.transform(self.lease(a['bundle']))['message'],'A')

    def test_A_B_C_keeps_A_C_and_drains_B_after_configured_window(self):
        a=self.deploy(overlap_seconds=200,patch_overlap_seconds=2)
        b=self.deploy('0.2.0','B',overlap_seconds=200,patch_overlap_seconds=2)
        c=self.deploy('0.2.1','C',overlap_seconds=200,patch_overlap_seconds=2)
        self.assertEqual(self.transform(self.lease(a['bundle']))['message'],'A')
        self.assertEqual(self.transform(self.lease(b['bundle']))['message'],'B')
        self.lease(c['bundle']);self.now[0]+=121;self.m.tick()
        status=self.m.status('pics','prod')
        ready={r['version'] for r in status['releases'] if r['ready']}
        self.assertEqual(ready,{'0.1.0','0.2.1'})
        self.assertEqual(self.transform(self.lease(c['bundle']))['message'],'C')
        with self.assertRaises(Denied):self.lease(b['bundle'])

    def test_explicit_A_C_selection_and_window_override(self):
        a=self.deploy();b=self.deploy('0.2.0','B')
        c=self.deploy('0.3.0','C',retain_versions=['0.1.0'],overlap_seconds=5,patch_overlap_seconds=0)
        self.m.tick()
        self.assertEqual({r['version'] for r in self.m.status('pics','prod')['releases'] if r['ready']},{'0.1.0','0.3.0'})
        self.now[0]+=6;self.m.tick()
        self.assertEqual({r['version'] for r in self.m.status('pics','prod')['releases'] if r['ready']},{'0.3.0'})

    def test_active_request_survives_retirement_deadline(self):
        a=self.deploy();lease=self.lease(a['bundle']);answers=[]
        thread=threading.Thread(target=lambda:answers.append(self.transform(lease,1000)));thread.start()
        end=time.monotonic()+3
        while not self.m.inflight and time.monotonic()<end:time.sleep(.01)
        b=self.deploy('0.2.0','B',overlap_seconds=0,patch_overlap_seconds=0)
        self.lease(b['bundle'])
        self.now[0]+=121;self.m.tick()
        self.assertTrue(next(r for r in self.m.status('pics','prod')['releases'] if r['bundle']==a['bundle'])['ready'])
        thread.join(4);self.assertEqual(answers[0]['message'],'A')
        self.m.tick()
        self.assertFalse(next(r for r in self.m.status('pics','prod')['releases'] if r['bundle']==a['bundle'])['ready'])

    def test_new_controller_adopts_worker_and_lease_without_fetch(self):
        a=self.deploy();lease=self.lease(a['bundle'])
        replacement=Manager(self.root,self.m.namespace,clock=lambda:self.now[0]);replacement.restore()
        self.assertEqual(replacement.status('pics','prod')['releases'][0]['pid'],a['pid'])
        self.assertEqual(replacement.transform('test-consumer',lease,{'operation':'thumbnail','request_id':'retry'})['message'],'A')

    def test_restart_restores_admitted_old_bundle_after_new_admission_cutoff(self):
        a=self.deploy();lease=self.lease(a['bundle'])
        b=self.deploy('0.2.0','B',overlap_seconds=1);self.lease(b['bundle'])
        self.now[0]+=2
        old=next(r for r in self.m.rows() if r['bundle']==a['bundle'])
        self.m.job(old,'bootout')
        until=time.monotonic()+5
        while self.m.job(old,'print').returncode==0 and time.monotonic()<until:time.sleep(.05)
        replacement=Manager(self.root,self.m.namespace,clock=lambda:self.now[0]);replacement.restore()
        self.assertTrue(next(r for r in replacement.status('pics','prod')['releases'] if r['bundle']==a['bundle'])['ready'])
        self.assertEqual(replacement.transform('test-consumer',lease,{'operation':'analyze','request_id':'resume'})['message'],'A')

    def test_mutated_same_version_bad_syntax_and_stale_generation_preserve_prod(self):
        a=self.deploy()
        for args in [(manifest(),payload('changed'),'b'*40,2),(manifest('0.2.0'),{'responses.py':b'not valid python ;'},'b'*40,2),
                     (manifest('0.2.0'),payload('B'),'b'*40,0)]:
            with self.subTest(args=args),self.assertRaises((Denied,SyntaxError)):self.m.deploy(*args)
        self.assertEqual(self.m.status('pics','prod')['releases'][0]['pid'],a['pid'])

    def test_dev_hot_reload_and_syntax_failure_preserve_prod_and_last_good(self):
        a=self.deploy();dev=self.deploy('0.0.0','dev',env='dev',expires=1010)
        source=self.root/'dev'/dev['bundle']/'responses.py'
        lease=self.m.lease('dev','pics','dev',dev['bundle'],'dev-lease')['lease']
        source.write_bytes(payload('edited')['responses.py'])
        value=self.m.transform('dev',lease,{'operation':'analyze','request_id':'dev-1'})
        self.assertEqual(value['message'],'edited');self.assertEqual(value['backend']['pid'],dev['pid'])
        source.write_bytes(b'syntax error ;')
        self.assertEqual(self.m.transform('dev',lease,{'operation':'analyze','request_id':'dev-2'})['message'],'edited')
        self.assertEqual(self.transform(self.lease(a['bundle']))['backend']['pid'],a['pid'])
        self.now[0]=1011;self.m.tick();self.assertFalse(self.m.status('pics','dev')['releases'][0]['ready'])

    def test_lease_owner_replay_scope_and_expiry(self):
        a=self.deploy();x=self.m.lease('one','pics','prod',a['bundle'],'same',2)
        self.assertEqual(x,self.m.lease('one','pics','prod',a['bundle'],'same',2))
        with self.assertRaises(Denied):self.m.lease('one','pics','prod',a['bundle'],'same',3)
        with self.assertRaises(Denied):self.m.transform('two',x['lease'],{})
        with self.assertRaises(Denied):self.m.transform('one',x['lease'],{},scope=('pics','dev'))
        self.now[0]+=3
        with self.assertRaises(Denied):self.m.transform('one',x['lease'],{})

    def test_shorter_overlap_denies_new_consumers_but_live_gateway_can_renew(self):
        a=self.deploy();lease=self.lease(a['bundle'])
        b=self.deploy('0.2.0','B',overlap_seconds=1)
        self.lease(b['bundle'])
        self.now[0]+=2
        with self.assertRaises(Denied):self.lease(a['bundle'])
        self.assertEqual(self.transform(lease)['message'],'A')
        self.m.renew('test-consumer',lease,('pics','prod'),30)
        self.m.tick();self.assertTrue(self.m.status('pics','prod')['releases'][0]['ready'])
        with self.assertRaises(Denied):self.m.renew('other',lease,('pics','prod'))
        with self.assertRaises(Denied):self.m.release('test-consumer',lease,('pics','dev'))
        self.m.release('test-consumer',lease,('pics','prod'));self.m.tick()
        self.assertFalse(self.m.status('pics','prod')['releases'][0]['ready'])
        with self.assertRaises(Denied):self.m.renew('test-consumer',lease,('pics','prod'))

    def test_candidate_and_partition_preserve_last_serving_until_verified_handoff(self):
        a=self.deploy();old=self.lease(a['bundle'],seconds=2)
        b=self.deploy('0.2.0','B',overlap_seconds=1)
        candidate=self.lease(b['bundle'],phase='candidate')
        self.now[0]+=3;self.m.tick()
        self.assertEqual(self.m.status('pics','prod')['serving'],a['bundle'])
        recovered=self.lease(a['bundle'])
        self.assertEqual(self.transform(recovered)['message'],'A')
        self.m.mark_serving('test-consumer',candidate,('pics','prod'))
        with self.assertRaises(Denied):self.m.mark_serving('test-consumer',recovered,('pics','prod'))
        self.m.release('test-consumer',recovered,('pics','prod'));self.m.tick()
        self.assertFalse(next(r for r in self.m.status('pics','prod')['releases'] if r['bundle']==a['bundle'])['ready'])
        self.assertEqual(self.m.status('pics','prod')['serving'],b['bundle'])

    def test_unchanged_component_advances_generation_without_restarting(self):
        a=self.deploy();self.deploy();self.gen+=1
        with self.assertRaises(Denied):self.m.deploy(manifest('0.2.0'),payload('B'),'a'*40,1)
        self.assertEqual(self.m.status('pics','prod')['releases'][0]['pid'],a['pid'])

    def test_worker_SIGKILL_restores_exact_bundle(self):
        a=self.deploy();row=self.m.rows()[0];self.m.job(row,'kill')
        end=time.monotonic()+10
        while time.monotonic()<end:
            try:
                now=self.m.health(row)
                if now['pid']!=a['pid']:break
            except Exception:pass
            time.sleep(.1)
        self.assertNotEqual(self.m.health(row)['pid'],a['pid'])
        self.assertEqual(self.transform(self.lease(a['bundle']))['message'],'A')

    def test_capacity_refusal_never_stops_existing_versions(self):
        a=self.deploy(retained_lines=1,max_running=2)
        b=self.deploy('0.2.0','B',retained_lines=1,max_running=2)
        with self.assertRaises(Denied):self.deploy('0.3.0','C',retained_lines=1,max_running=2)
        self.assertEqual(self.transform(self.lease(a['bundle']))['message'],'A')
        self.assertEqual(self.transform(self.lease(b['bundle']))['message'],'B')

    def test_changed_master_rejects_candidate_and_preserves_policy_only_current(self):
        a=self.deploy()
        def reject():raise Denied('master_changed_during_prepare')
        with self.assertRaises(Denied):
            self.m.deploy(manifest(overlap_seconds=10),payload(),'b'*40,2,approve=reject)
        self.assertEqual(self.transform(self.lease(a['bundle']))['backend']['pid'],a['pid'])
        with self.assertRaises(Denied):
            self.m.deploy(manifest('0.2.0'),payload('B'),'b'*40,2,approve=reject)
        candidate=next(r for r in self.m.rows() if r['version']=='0.2.0')
        self.assertNotEqual(self.m.job(candidate,'print').returncode,0)
        self.assertEqual(self.m.status('pics','prod')['current'],a['bundle'])

    def test_backwards_clock_does_not_retire_or_extend_access(self):
        a=self.deploy();self.m.tick();self.now[0]-=10
        self.assertTrue(self.m.tick()['clock_backwards'])
        with self.assertRaises(Denied):self.lease(a['bundle'])



class TicketLifecycle(unittest.TestCase):
    setUp=Lifecycle.setUp
    tearDown=Lifecycle.tearDown
    deploy=Lifecycle.deploy
    lease=Lifecycle.lease
    def test_development_edit_drains_jobs_without_changing_prod_or_context(self):
        import base64
        from service import Service
        from unittest.mock import patch
        prod=self.deploy()
        service=Service({'root':str(self.root),'namespace':self.m.namespace,'principals':[]});service.manager=self.m
        definition=dict(manifest('0.3.0'),schema=2,protocol=2,stub_only=False,capability='job-ticket-v1')
        script=b'''import threading
_jobs=[]
def configure(context):
    assert context['development']['origin']=='https://fixture.tail.ts.net:10550'
def active_jobs():return list(_jobs)
def respond(r):
    _jobs.append(r['job_id'])
    timer=threading.Timer(1.5,lambda:_jobs.remove(r['job_id']));timer.daemon=True;timer.start()
    return {'accepted':True,'job_id':r['job_id']}
'''
        context={'origin':'https://fixture.tail.ts.net:10550','access_token':'x'*43}
        message={'action':'dev-sync','app':'pics','manifest':definition,'files':{'responses.py':base64.b64encode(script).decode()},'ttl_seconds':10,'runtime_context':context}
        with patch('service.time.time',side_effect=lambda:self.now[0]):
            dev=service.admin(message)
            again=service.admin(message);self.assertEqual(dev['pid'],again['pid'])
            lease=self.m.lease('dev','pics','dev',dev['bundle'],'work',5)['lease']
            body={'operation':'dispatch','request_id':'safe','job_id':str(uuid.uuid4()),'ticket':'x'*43}
            self.m.transform('dev',lease,body,scope=('pics','dev'))
            with self.assertRaises(Denied):service.admin(dict(message,runtime_context=dict(context,access_token='y'*43)))
            edited=dict(message,files={'responses.py':base64.b64encode(script+b'\n# edit\n').decode()})
            latest=service.admin(edited);self.assertNotEqual(latest['bundle'],dev['bundle'])
            self.now[0]+=11;self.m.tick()
            self.assertTrue(next(r for r in self.m.status('pics','dev')['releases'] if r['bundle']==dev['bundle'])['ready'])
            with self.assertRaises(Denied):self.m.renew('dev',lease,('pics','dev'),120)
            time.sleep(1.6);self.m.tick()
            self.assertFalse(any(r['ready'] for r in self.m.status('pics','dev')['releases']))
        self.assertEqual(self.m.health(next(r for r in self.m.rows() if r['bundle']==prod['bundle']))['pid'],prod['pid'])
    def test_ticket_ack_tracks_background_jobs_and_adopts_both_protocols(self):
        a=self.deploy()
        definition=dict(manifest('0.3.0',patch_overlap_seconds=0),schema=2,protocol=2,stub_only=False,
                        capability='job-ticket-v1',files=['responses.py','image_bridge.swift'])
        script=b'''import threading
_jobs=[]
def configure(context):
    assert context['app']=='pics'
def active_jobs():return list(_jobs)
def respond(r):
    _jobs.append(r['job_id'])
    timer=threading.Timer(1.5,lambda:_jobs.remove(r['job_id']));timer.daemon=True;timer.start()
    return {'accepted':True,'job_id':r['job_id']}
'''
        b=self.m.deploy(definition,{'responses.py':script,'image_bridge.swift':b'// synthetic fixture'},'b'*40,2)
        lease=self.lease(b['bundle'])
        body={'operation':'dispatch','request_id':uuid.uuid4().hex,'job_id':str(uuid.uuid4()),'ticket':'x'*43}
        result=self.m.transform('test-consumer',lease,body,scope=('pics','prod'))
        self.assertFalse(result['stub']);self.assertTrue(result['accepted'])
        self.assertGreater(self.m.health(next(r for r in self.m.rows() if r['bundle']==b['bundle']))['inflight'],0)
        with self.assertRaises(Denied):self.m.transform('another-principal',lease,body,scope=('pics','prod'))
        with self.assertRaises(Denied):self.m.transform('test-consumer',lease,dict(body,ticket='bad'),scope=('pics','prod'))
        replacement=Manager(self.root,self.m.namespace,clock=lambda:self.now[0]);replacement.restore()
        self.assertEqual(replacement.status('pics','prod')['current'],b['bundle'])
        self.assertEqual(replacement.health(next(r for r in self.m.rows() if r['bundle']==a['bundle']))['pid'],a['pid'])
        self.assertEqual(replacement.health(next(r for r in self.m.rows() if r['bundle']==b['bundle']))['pid'],b['pid'])

if __name__=='__main__':unittest.main(verbosity=2)
