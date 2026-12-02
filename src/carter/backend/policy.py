"""Source-owned release policy and deterministic component identities."""
import hashlib
import json
import re

DEFAULT = {'overlap_seconds': 86400, 'retained_lines': 2,
           'patch_overlap_seconds': 300, 'retain_versions': [], 'max_running': 4}
VERSION = re.compile(r'^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
APP = re.compile(r'^[a-z][a-z0-9-]{0,31}$')
SHA = re.compile(r'^[0-9a-f]{40}$')
DIGEST = re.compile(r'^[0-9a-f]{64}$')


class Denied(Exception):
    pass


def demand(condition, code):
    if not condition:raise Denied(code)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def version(value):
    demand(isinstance(value, str) and VERSION.fullmatch(value), 'invalid_version')
    return tuple(int(n) for n in value.split('.'))


def validate(raw):
    base={'schema','app','version','protocol','runtime','stub_only','files','rollout'}
    demand(type(raw) is dict and type(raw.get('schema')) is int and raw['schema'] in (1,2),'manifest_fields')
    demand(set(raw)==base | ({'capability'} if raw['schema']==2 else set()),'manifest_fields')
    demand(type(raw['protocol']) is int and raw['protocol']==raw['schema'],'unsupported_protocol')
    demand(isinstance(raw['app'],str) and APP.fullmatch(raw['app']), 'invalid_app')
    version(raw['version'])
    demand(raw['runtime']=='python3.9','unsupported_capability')
    if raw['schema']==1:
        demand(raw['stub_only'] is True and raw['files']==['responses.py'],'unsupported_capability')
    else:
        demand(raw['stub_only'] is False and raw['capability']=='job-ticket-v1','unsupported_capability')
        demand(type(raw['files']) is list and 1<=len(raw['files'])<=8 and raw['files'][0]=='responses.py' and
               len(set(raw['files']))==len(raw['files']) and all(type(n) is str and
               re.fullmatch(r'[a-z][a-z0-9_]{0,40}\.(py|swift)',n) for n in raw['files']),'file_inventory')
    policy = dict(DEFAULT)
    demand(type(raw['rollout']) is dict and not set(raw['rollout'])-set(policy), 'rollout_fields')
    policy.update(raw['rollout'])
    for key, low, high in [('overlap_seconds',0,604800),('patch_overlap_seconds',0,86400),
                           ('retained_lines',1,4),('max_running',2,8)]:
        demand(type(policy[key]) is int and low<=policy[key]<=high, 'invalid_'+key)
    demand(policy['max_running']>=policy['retained_lines']+1, 'candidate_capacity_required')
    demand(type(policy['retain_versions']) is list and
           len(set(policy['retain_versions']))==len(policy['retain_versions']) and
           len(policy['retain_versions'])<policy['retained_lines'], 'retained_version_limit')
    for item in policy['retain_versions']:version(item)
    return dict(raw,rollout=policy)


def identity(manifest, files):
    manifest=validate(manifest)
    demand(set(files)==set(manifest['files']) and all(isinstance(v,bytes) and len(v)<=65536 for v in files.values()), 'file_inventory')
    closure={key:manifest[key] for key in ('app','version','protocol','runtime','stub_only')}
    if manifest['schema']==2:closure.update(schema=2,capability=manifest['capability'])
    closure['files']={name:digest(data) for name,data in files.items()}
    return digest(encode(closure))


def retirement(current, releases, policy, now):
    """Deadlines, not kills. Leases/inflight are enforced separately by runtime.

    Current + explicit versions win. Remaining slots select the latest patch of
    recent minor lines; superseded patches get the shorter patch grace. A new
    policy can extend a selected old line's window without extending old leases.
    """
    policy=dict(DEFAULT,**policy)
    index={r['version']:r for r in releases}
    demand(current in index, 'missing_current')
    demand(all(v in index for v in policy['retain_versions']), 'retained_version_unavailable')
    selected=[current]+[v for v in policy['retain_versions'] if v!=current]
    demand(len(selected)<=policy['retained_lines'], 'retained_version_limit')
    lines={version(v)[:2] for v in selected}
    for row in sorted(releases,key=lambda r:version(r['version']),reverse=True):
        value=row['version'];line=version(value)[:2]
        if value not in selected and line not in lines and len(selected)<policy['retained_lines']:
            selected.append(value);lines.add(line)
    deadlines={}
    for row in releases:
        value=row['version']
        if value==current:deadlines[value]=None
        elif value in selected:deadlines[value]=now+policy['overlap_seconds']
        else:
            proposed=now+policy['patch_overlap_seconds']
            previous=row.get('retire_at')
            deadlines[value]=min(previous,proposed) if previous is not None else proposed
    return deadlines
