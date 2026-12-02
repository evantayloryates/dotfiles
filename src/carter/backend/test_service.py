import base64
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock

from policy import Denied
from service import Service,read_json
from source import Source
from test_policy import manifest


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='carter-backend-auth-test-'))
        self.s=Service({'root':str(self.root),'namespace':'com.taylor.carter-backend-test.12345678','principals':[
            {'id':'pics-prod','app':'pics','environment':'prod','token_sha256':hashlib.sha256(b'fixture').hexdigest()}]})
    def tearDown(self):shutil.rmtree(self.root)
    def test_unknown_token_denied(self):
        with self.assertRaises(Denied):self.s.principal('wrong')
    def test_principal_cannot_override_app_environment_or_deploy(self):
        actor=self.s.principal('fixture')
        for path,body in [('/v1/deploy',{}),('/v1/admin',{}),('/v1/reserve',{'app':'other','environment':'dev'}),('/dev',None)]:
            with self.subTest(path=path),self.assertRaises(Denied):self.s.public(actor,path,body)
    def test_scope_is_derived_from_server_principal(self):
        self.s.manager=Mock();self.s.manager.lease.return_value={'lease':'fixture'}
        actor=self.s.principal('fixture');payload={'bundle':'a'*64,'request_id':'x','seconds':30}
        self.s.public(actor,'/v1/reserve',payload)
        self.s.manager.lease.assert_called_once_with('pics-prod','pics','prod','a'*64,'x',30,phase='serving')
    def test_duplicate_fields_and_nonfinite_json_rejected(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}'):
            with self.assertRaises(ValueError):read_json(raw)
    def test_source_outage_does_not_modify_existing_catalog(self):
        fake=Mock();fake.head.side_effect=RuntimeError('provider unavailable')
        self.s.source=fake;self.s.manager=Mock();self.s.poll()
        self.s.manager.deploy.assert_not_called();self.assertEqual(self.s.last_error,'RuntimeError')
    def test_no_change_in_trunk_does_not_rebuild_or_extend_retirement(self):
        fake=Mock();fake.head.return_value='a'*40
        self.s.observed='a'*40;self.s.source=fake;self.s.poll();fake.approved.assert_not_called()
    def test_untrusted_admin_command_denied(self):
        for message in ({'action':'exec','command':'sh'},{'action':'deploy','app':'pics'}):
            with self.assertRaises(Denied):self.s.admin(message)
    def test_ticket_dev_context_rejects_external_origins_or_legacy_schema(self):
        definition=dict(manifest('0.3.0'),schema=2,protocol=2,stub_only=False,capability='job-ticket-v1')
        body={'action':'dev-sync','app':'pics','manifest':definition,'files':{'responses.py':base64.b64encode(b'pass').decode()},'ttl_seconds':100}
        for origin in ('http://local.tail.ts.net','https://example.com','https://local.tail.ts.net/path','https://user@local.tail.ts.net','https://local.tail.ts.net?x=1'):
            with self.subTest(origin=origin),self.assertRaises(Denied):
                self.s.admin(dict(body,runtime_context={'origin':origin,'access_token':'a'*43}))
        self.s.manager=Mock()
        context={'origin':'https://local.tail.ts.net:10550','access_token':'a'*43}
        self.s.admin(dict(body,runtime_context=context))
        self.assertEqual(self.s.manager.deploy.call_args.kwargs['runtime_context'],context)
        with self.assertRaises(Denied):self.s.admin(dict(body,manifest=manifest(),runtime_context=context))


class SourceClosure(unittest.TestCase):
    def setUp(self):
        self.source=Source.__new__(Source);self.source.reader=Mock();self.raw=b'def respond(r): return {"stub":True}\n'
        self.path='apps/pics/carter/responses.py'
        self.value={'type':'file','path':self.path,'encoding':'base64','size':len(self.raw),
          'sha':hashlib.sha1(b'blob '+str(len(self.raw)).encode()+b'\0'+self.raw).hexdigest(),
          'content':base64.b64encode(self.raw).decode()}
        self.source.reader.get.return_value=self.value
    def test_exact_blob_and_revision_are_required(self):
        self.assertEqual(self.source.file(self.path,'a'*40,{self.path:'100644'}),self.raw)
        self.assertIn('ref='+('a'*40),self.source.reader.get.call_args.args[0])
    def test_symlink_rejected_before_read(self):
        with self.assertRaises(Denied):self.source.file(self.path,'a'*40,{self.path:'120000'})
        self.source.reader.get.assert_not_called()
    def test_provider_blob_corruption_rejected(self):
        self.value['content']=base64.b64encode(b'wrong').decode()
        with self.assertRaises(Denied):self.source.file(self.path,'a'*40,{self.path:'100644'})
    def test_wrong_file_identity_and_oversize_rejected(self):
        for extra in ({'path':'other'},{'size':65537},{'type':'dir'}):
            self.source.reader.get.return_value=dict(self.value,**extra)
            with self.subTest(extra=extra),self.assertRaises(Denied):self.source.file(self.path,'a'*40,{self.path:'100644'})


if __name__=='__main__':unittest.main(verbosity=2)
