"""Real owned launchd development endpoints; never touches production jobs."""
import base64
import http.client
import json
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
import uuid

from development import Development
from manager import atomic
from policy import Denied,encode


class DevelopmentLifecycle(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='carter-dev-api-test-'));self.dev=Development(self.root,'com.taylor.carter-backend-test.'+uuid.uuid4().hex[:8])
        self.manifest={'schema':1,'app':'pics','entrypoint':'api.py','files':['api.py']}
    def tearDown(self):
        self.dev.stop('pics');end=time.monotonic()+10
        while self.dev.pid('pics') and time.monotonic()<end:time.sleep(.1)
        self.assertIsNone(self.dev.pid('pics'));shutil.rmtree(str(self.root))
    def sync(self,message='A',source=None):
        code=source or ('import time\ndef handle(v,context=None):\n if v.get("rate"):return 429,{"error":"provider_rate_limited"}\n time.sleep(v.get("delay",0));return 200,{"message":'+repr(message)+'}\n')
        return self.dev.sync('pics',self.manifest,{'api.py':base64.b64encode(code.encode()).decode()},120)
    def request(self,body=None,token=None,path='/v1/infer',headers=None):
        p=self.dev.directory('pics');cfg=json.loads((p/'config.json').read_text());ready=json.loads((p/'ready.json').read_text())
        channel=http.client.HTTPConnection('127.0.0.1',ready['port'],timeout=5)
        try:
            channel.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),
                headers or {'Content-Type':'application/json','Authorization':'Bearer '+(cfg['token'] if token is None else token)})
            r=channel.getresponse();return r.status,json.loads(r.read()),dict(r.getheaders())
        finally:channel.close()
    def test_auth_first_start_hot_reload_and_same_pid(self):
        first=self.sync();self.assertTrue(first['running'])
        self.assertEqual(self.request({})[1]['message'],'A')
        self.assertEqual(self.request({},token='invalid')[0],401)
        self.assertEqual(self.request({},path='/v1/deploy')[0],404)
        self.assertEqual(self.request()[0],404)
        second=self.sync('B');self.assertEqual(first['pid'],second['pid']);self.assertNotEqual(first['revision'],second['revision'])
        self.assertEqual(self.request({})[1]['message'],'B')
        self.assertNotIn('token',first)
    def test_bad_edit_last_good_and_expiry(self):
        first=self.sync()
        with self.assertRaises(SyntaxError):self.sync(source='not python !')
        bad=self.sync(source='raise RuntimeError("synthetic import failure")\n')
        self.assertTrue(bad['reload_error']);self.assertEqual(first['pid'],bad['pid'])
        self.assertEqual(self.request({})[1]['message'],'A')
        cfg=json.loads((self.dev.directory('pics')/'config.json').read_text());cfg['expires']=time.time()-1
        atomic(self.dev.directory('pics')/'config.json',encode(cfg))
        self.assertEqual(self.request({})[0],410);self.dev.tick()
    def test_capacity_and_declared_source_bounds(self):
        self.sync();answers=[]
        t=threading.Thread(target=lambda:answers.append(self.request({'delay':.8})));t.start();time.sleep(.2)
        busy=self.request({});self.assertEqual(busy[0],429);self.assertEqual(busy[2].get('Retry-After'),'1');t.join();self.assertEqual(answers[0][0],200)
        limited=self.request({'rate':True});self.assertEqual(limited[0],429);self.assertNotIn('Retry-After',limited[2])
        with self.assertRaises(Denied):self.dev.sync('pics',dict(self.manifest,entrypoint='../other.py'),{},10)
        with self.assertRaises(Denied):self.dev.sync('pics',self.manifest,{'api.py':'eA=='},7201)
    def test_parallel_http_and_reload_wait_for_every_request(self):
        self.manifest['http_concurrency']=3;first=self.sync();answers=[]
        threads=[threading.Thread(target=lambda:answers.append(self.request({'delay':1.2}))) for _ in range(3)]
        for t in threads:t.start()
        end=time.monotonic()+4
        while time.monotonic()<end:
            if self.dev.status('pics').get('active_http')==3:break
            time.sleep(.02)
        self.assertEqual(self.dev.status('pics')['active_http'],3)
        # Even a body larger than a socket buffer must receive a structured 429.
        self.assertEqual(self.request({'extra':'x'*130000})[0],429)
        second=self.sync('B')
        for t in threads:t.join(3)
        self.assertEqual([a[1]['message'] for a in answers],['A']*3)
        self.assertTrue(all(a[1]['backend']['revision']==first['revision'] for a in answers))
        self.assertEqual(first['pid'],second['pid']);self.assertEqual(self.request({})[1]['message'],'B')
        with self.assertRaises(Denied):self.dev.sync('pics',dict(self.manifest,http_concurrency=17),{},120)

    def test_explicit_stop_rotates_session_credential_on_restart(self):
        self.sync();path=self.dev.directory('pics')/'config.json';old=json.loads(path.read_text())
        self.dev.stop('pics');end=time.monotonic()+10
        while self.dev.pid('pics') and time.monotonic()<end:time.sleep(.1)
        self.sync();new=json.loads(path.read_text())
        self.assertNotEqual(old['session'],new['session']);self.assertNotEqual(old['token'],new['token'])
        self.assertEqual(self.request({},token=old['token'])[0],401)

    def test_synchronized_sixteen_connection_burst(self):
        self.manifest['http_concurrency']=16;self.sync();barrier=threading.Barrier(16);answers=[];errors=[]
        def one():
            try:
                barrier.wait(timeout=5);answers.append(self.request({'delay':.2})[0])
            except Exception as error:errors.append(type(error).__name__)
        threads=[threading.Thread(target=one) for _ in range(16)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(8)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(errors,[]);self.assertEqual(sorted(answers),[200]*16)

    def test_controller_adopts_worker_and_cached_restart(self):
        first=self.sync();other=Development(self.root,self.dev.namespace);other.restore()
        self.assertEqual(other.status('pics')['pid'],first['pid'])
        self.dev.job('pics','bootout');end=time.monotonic()+10
        while self.dev.pid('pics') and time.monotonic()<end:time.sleep(.1)
        other.restore();end=time.monotonic()+10
        while time.monotonic()<end:
            if other.status('pics')['running']:break
            time.sleep(.1)
        self.assertTrue(other.status('pics')['running']);self.assertNotEqual(other.status('pics')['pid'],first['pid'])
        self.assertEqual(self.request({})[1]['message'],'A')


if __name__=='__main__':unittest.main(verbosity=2)
