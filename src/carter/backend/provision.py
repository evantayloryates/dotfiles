#!/usr/bin/env python3
"""Idempotently escrow one app credential and stage only its scoped consumers.

Carter stores its hash. Secret values travel broker memory -> Railway stdin,
never arguments, source, logs or Carter's filesystem. No deployment is started.
"""
import argparse
import re
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

ACCOUNT='7VFHSPIKIVERNPF7AU5VCUIJII'
VAULT='ic3xdwmtaekbrxummdmovsojwe'
TITLE='Carter InFrame Backend Gateway'
OP='/Users/taylor/dotfiles/bin/op'
PROJECT='a47bba25-fbfd-4199-90d9-53e8dee30d56'
SERVICE='350e74fd-e15f-423c-85f5-528f0b48a6a7'
ENVIRONMENT='544e4ed9-3d2b-4419-adeb-3bfa2e2a4928'


def broker(args,data=None):
    result=subprocess.run([OP,*args,'--account',ACCOUNT],input=data,capture_output=True,text=True,
        env=dict(os.environ,OP_BROKER_CALLER='carter-inframe-backend-v0'),timeout=65)
    if result.returncode:raise RuntimeError('1Password broker exit '+str(result.returncode))
    return result.stdout


def provision(app='pics'):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,31}',app):raise RuntimeError('invalid app')
    title=TITLE if app=='pics' else 'Carter '+app+' Backend Gateway'
    principal_id='railway-'+app+'-prod'
    prefix=app.replace('-','_').upper()+'__'
    items=json.loads(broker(['item','list','--vault',VAULT,'--format=json']))
    matches=[item for item in items if item['title']==title]
    if len(matches)>1:raise RuntimeError('ambiguous broker item')
    if matches:
        reference='op://'+VAULT+'/'+matches[0]['id']+'/credential'
        token=broker(['read',reference]).strip()
    else:
        token=secrets.token_urlsafe(32)
        item=json.loads(broker(['item','template','get','API Credential','--format=json']))
        item.update(title=title,category='API_CREDENTIAL')
        for field in item['fields']:
            if field.get('id')=='credential':field['value']=token
        result=json.loads(broker(['item','create','-','--vault',VAULT,'--format=json'],json.dumps(item)))
        reference='op://'+VAULT+'/'+result['id']+'/credential'
        if not hmac.compare_digest(token,broker(['read',reference]).strip()):raise RuntimeError('escrow readback failed')
    if len(token)<32:raise RuntimeError('invalid stored credential')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import carter
    principal={'id':principal_id,'app':app,'environment':'prod',
               'token_sha256':hashlib.sha256(token.encode()).hexdigest()}
    code='''import json,os,subprocess
from pathlib import Path
b=Path('/Users/taylor/Library/Application Support/carter-backend')
p=b/'config.json';config=json.loads(p.read_text())
principal=json.loads(%r)
rows=[v for v in config['principals'] if v['id']!=principal['id']]
rows.append(principal);changed=rows!=config['principals'];config['principals']=rows
if changed:
 t=p.with_suffix('.next');t.write_text(json.dumps(config,indent=2)+'\\n');t.chmod(0o600);os.replace(str(t),str(p))
 subprocess.run(['/bin/launchctl','kickstart','-k','gui/501/com.taylor.carter-backend'],capture_output=True,check=True)
print(json.dumps({'principal_installed':True,'changed':changed,'hash_only':True}))
'''%json.dumps(principal)
    result=subprocess.run(carter.ssh_args(carter.host_config())+['python3 -'],input=code,capture_output=True,text=True,timeout=30)
    if result.returncode:raise RuntimeError('Carter principal setup failed')
    print(result.stdout.strip())
    for key,value in [(prefix+'CARTER_TOKEN',token),(prefix+'CARTER_ENABLED','1')]:
        result=subprocess.run(['railway','variable','set','--project',PROJECT,'--service',SERVICE,
              '--environment',ENVIRONMENT,'--skip-deploys','--stdin',key],input=value,capture_output=True,text=True,timeout=35)
        if result.returncode:raise RuntimeError('Railway variable staging failed: '+key)
    receipt={'account':ACCOUNT,'vault':VAULT,'reference':reference,'principal':principal_id,
             'app':app,'environment':'prod','railway_variables_staged':True,'deployment_started':False}
    Path(__file__).with_name('credential.json' if app=='pics' else 'credential-'+app+'.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--app',default='pics')
    provision(parser.parse_args().app)
