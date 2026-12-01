"""Read exact passing trunk source with Carter's existing narrow GitHub App."""
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
import time

from policy import Denied,demand,validate


class Source:
    def __init__(self,ci_config):
        config=json.loads(Path(ci_config).read_text())
        sys.path.insert(0,str(Path(ci_config).parent))
        from runtime import MachineAuth  # Installed collector runtime, not this module.
        from github_ci import GitHubActions
        self.auth=MachineAuth(config);self.reader=GitHubActions(api=self.auth.get)
    def head(self):
        return self.reader.get('git/ref/heads/master',time.monotonic()+15)['object']['sha']
    def file(self,path,sha,inventory):
        demand(inventory.get(path)=='100644','source_file_mode')
        value=self.reader.get('contents/'+path+'?ref='+sha,time.monotonic()+15)
        demand(value.get('type')=='file' and value.get('path')==path and
               value.get('encoding')=='base64' and type(value.get('size')) is int and value['size']<=65536,'source_file')
        raw=base64.b64decode(value['content'],validate=False)
        demand(len(raw)==value['size'] and hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==value['sha'],'source_blob_identity')
        return raw
    def approved(self):
        sha=self.head()
        candidates=self.reader.run_list(sha,time.monotonic()+20)
        eligible=[r for r in candidates if r['event']=='push' and r['head_branch']=='master']
        demand(eligible,'CI_pending')
        run=max(eligible,key=lambda r:(r['run_number'],r['run_attempt']))
        query={'source_sha':sha,'run_id':run['id'],'attempt':run['run_attempt']}
        proof=self.reader.verify(query)
        tree=self.reader.get('git/trees/'+sha+'?recursive=1',time.monotonic()+15)
        demand(tree.get('truncated') is False and type(tree.get('tree')) is list and len(tree['tree'])<=20000,'source_inventory_incomplete')
        inventory={entry['path']:entry.get('mode') for entry in tree['tree']}
        manifests=[]
        for path in sorted(inventory):
            match=re.fullmatch(r'apps/([a-z][a-z0-9-]{0,31})/carter/release.json',path)
            if not match:continue
            manifest=validate(json.loads(self.file(path,sha,inventory)))
            demand(manifest['app']==match.group(1),'source_app_mismatch')
            files={name:self.file(path.rsplit('/',1)[0]+'/'+name,sha,inventory) for name in manifest['files']}
            manifests.append((manifest,files))
        demand(len(manifests)<=100,'source_app_limit')
        return sha,run['id'],proof,manifests
