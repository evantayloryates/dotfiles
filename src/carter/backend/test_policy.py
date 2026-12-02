import unittest
from policy import DEFAULT,Denied,identity,retirement,validate


def manifest(v='0.1.0',**policy):
    return {'schema':1,'app':'pics','version':v,'protocol':1,'runtime':'python3.9',
            'stub_only':True,'files':['responses.py'],'rollout':policy}


class ReleasePolicy(unittest.TestCase):
    def test_defaults_keep_previous_minor_and_new_patch(self):
        rows=[{'version':v,'retire_at':None} for v in ('0.1.0','0.2.0','0.2.1')]
        value=retirement('0.2.1',rows,DEFAULT,100)
        self.assertEqual(value,{'0.1.0':86500,'0.2.0':400,'0.2.1':None})

    def test_first_deploy_needs_no_previous_release(self):
        self.assertEqual(retirement('0.1.0',[{'version':'0.1.0'}],DEFAULT,100),{'0.1.0':None})

    def test_explicit_retention_keeps_A_and_C_across_three_minor_lines(self):
        rows=[{'version':v} for v in ('1.0.0','1.1.0','1.2.0')]
        p=dict(DEFAULT,retain_versions=['1.0.0'],overlap_seconds=20,patch_overlap_seconds=0)
        self.assertEqual(retirement('1.2.0',rows,p,100),{'1.0.0':120,'1.1.0':100,'1.2.0':None})

    def test_numeric_semver_not_lexical(self):
        rows=[{'version':v} for v in ('1.8.0','1.9.0','1.10.0')]
        result=retirement('1.10.0',rows,DEFAULT,0)
        self.assertEqual(result['1.9.0'],86400)
        self.assertEqual(result['1.8.0'],300)

    def test_rollback_selects_old_version_without_losing_newer_draining(self):
        rows=[{'version':'1.0.0'},{'version':'2.0.0'}]
        result=retirement('1.0.0',rows,DEFAULT,0)
        self.assertIsNone(result['1.0.0']);self.assertEqual(result['2.0.0'],86400)

    def test_superseded_patch_deadline_never_extends(self):
        result=retirement('1.1.2',[{'version':'1.1.0','retire_at':20},{'version':'1.1.2'}],DEFAULT,100)
        self.assertEqual(result['1.1.0'],20)

    def test_missing_explicit_retention_is_rejected(self):
        with self.assertRaises(Denied):retirement('1.0.0',[{'version':'1.0.0'}],dict(DEFAULT,retain_versions=['0.1.0']),0)

    def test_policy_changes_do_not_change_code_identity(self):
        source={'responses.py':b'def respond(r): return {"stub": True}\n'}
        self.assertEqual(identity(manifest(),source),identity(manifest(overlap_seconds=10),source))
        self.assertNotEqual(identity(manifest(),source),identity(manifest(),{'responses.py':source['responses.py']+b'#patch\n'}))

    def test_unsafe_paths_hooks_runtime_and_unbounded_policy_rejected(self):
        for raw in [dict(manifest(),files=['../secret']),dict(manifest(),command='sh'),
                    dict(manifest(),runtime='system-node'),dict(manifest(),stub_only=False),
                    manifest(overlap_seconds=-1),manifest(retained_lines=3,max_running=3),
                    manifest(retain_versions=['0.1.0','0.2.0']),manifest(patch_overlap_seconds=True)]:
            with self.subTest(raw=raw),self.assertRaises(Denied):validate(raw)



class TicketPolicy(unittest.TestCase):
    def test_explicit_ticket_capability_hashes_every_declared_file(self):
        m=dict(manifest('0.3.0'),schema=2,protocol=2,stub_only=False,capability='job-ticket-v1',files=['responses.py','image_bridge.swift'])
        files={'responses.py':b'def respond(r): return {}','image_bridge.swift':b'// synthetic'}
        validate(m)
        self.assertNotEqual(identity(m,files),identity(m,dict(files,**{'image_bridge.swift':b'// changed'})))
        for bad in [dict(m,files=['responses.py','../image.swift']),dict(m,capability='arbitrary-exec'),dict(m,files=['responses.py','x.sh']),dict(m,protocol=1),dict(m,stub_only=True)]:
            with self.subTest(bad=bad),self.assertRaises(Denied):validate(bad)

if __name__=='__main__':unittest.main(verbosity=2)
