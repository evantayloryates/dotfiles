#!/usr/bin/env python3
"""Deterministic incident relay. No model calls for idle/absent targets."""
import datetime as dt
import fcntl
import json
import os
import pathlib
import re
import subprocess
import uuid
import watcher
from btle_watch import ROOT

BASELINE = '2026-10-11T18:37:08.934414+00:00'
DISPATCH = pathlib.Path(__file__).with_name('btle_event_dispatch.mjs')
HEALTH = ('health','focus:health')
FOLD_INCIDENTS = 3      # More never-sent incidents than this become one summary.
FOLD_EVENTS = 60        # So does a never-sent backlog holding more events than this.
MAX_MESSAGES = 3        # New messages per pass.
MAX_RECONCILE = 3       # Read-only lookups of uncertain messages per pass.
BACKOFF_SECONDS, BACKOFF_CAP = 600, 4*3600              # Whole transport.
RECONCILE_SECONDS, RECONCILE_CAP = 3600, 24*3600        # One uncertain message.

def daemon_socket():
    """Same path as codex-paths.mjs; a dangling link counts as missing."""
    home=os.environ.get('CODEX_HOME') or pathlib.Path.home()/'.codex'
    return pathlib.Path(home)/'app-server-control/app-server-control.sock'

def later(now, failures, base, cap):
    delay=min(cap,base*2**min(max(failures,1)-1,20))
    return (dt.datetime.fromisoformat(now)+dt.timedelta(seconds=delay)).isoformat()

def waiting(entry, now, cap):
    """Is a recorded backoff still running? A time beyond the cap means the clock moved."""
    due=entry.get('next_attempt_at')
    if not due:return False
    left=(dt.datetime.fromisoformat(due)-dt.datetime.fromisoformat(now)).total_seconds()
    return 0<left<=cap

def capture_time(event_id):
    return event_id.partition(':diagnostics:')[2]

def pending_ids(state):
    """Event IDs already waiting, including those folded into an undelivered summary."""
    return {eid for p in state.get('pending',{}).values()
            for eid in [e.get('id') for e in p.get('events',[])]+p.get('covers',[]) if eid}

def receipt_health(root, state):
    """Match callback receipt by exact client ID; queue acceptance is separate."""
    receipts=set()
    for path in (root/'event-receipts.json',root.parent/'focus/event-receipts.json'):
        try:
            data=json.loads(path.read_text())
        except (FileNotFoundError, ValueError):
            continue
        records=data if isinstance(data,list) else data.get('receipts',[data] if data.get('clientUserMessageId') else []) if isinstance(data,dict) else []
        for item in records:
            if isinstance(item,dict) and item.get('clientUserMessageId'):
                receipts.add(item['clientUserMessageId'])
    for item in state.get('deliveries',[]):
        item['receipt_status']='received' if item['client_id'] in receipts else 'not_verified'
    state['delivery_health']={
        'accepted':len(state.get('deliveries',[])),
        'received':sum(x['receipt_status']=='received' for x in state.get('deliveries',[])),
        'unverified':sum(x['receipt_status']!='received' for x in state.get('deliveries',[])),
        'pending':len(state.get('pending',{})),
        'summarized_incidents':sum(e.get('incidents',0) for p in state.get('pending',{}).values()
                                   if 'covers' in p for e in p['events']),
        'transport':state.get('transport',{}).get('status','unknown'),
        'limits':'Queue acceptance is not chat receipt. Missing receipts never trigger a resend; reconcile pending sends by exact client ID. '
                 'A pending summary:* entry stands for summarized_incidents never-sent incidents; full detail is in its archives.'}

def focus_events(root, state):
    try:
        return _focus_events(root,state)
    except (OSError,ValueError,KeyError,TypeError):
        state['focus_health']='unreadable focus evidence'
        if 'focus:health:failure' in set(state.get('acknowledged',[]))|pending_ids(state):return {}
        return {'focus:health':[dict(id='focus:health:failure',kind='monitoring_failure',
                                   source='pressure-focus',incident='focus:health',status='unreadable evidence')]}


def _focus_events(root, state):
    """One completed pressure capture and one recovery per incident, not per rotation."""
    focus=root.parent/'focus'
    if not (focus/'status.json').exists():return {}
    groups={};ack=set(state.get('acknowledged',[]));seen=ack|pending_ids(state)
    status=json.loads((focus/'status.json').read_text())
    age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(status['timestamp'])).total_seconds()
    health='healthy' if 0<=age<60 and status.get('health')=='ok' else 'stale or degraded'
    state['focus_health']=health
    if health!='healthy' and 'focus:health:failure' not in seen:
        groups['focus:health']=[dict(id='focus:health:failure',kind='monitoring_failure',source='pressure-focus',
                                    incident='focus:health',status=status.get('health',status.get('state')))]
    if health=='healthy' and 'focus:health:failure' in ack:
        state['acknowledged'].remove('focus:health:failure')
    path=focus/'incidents.json'
    if not path.exists():return groups
    for incident in json.loads(path.read_text()).get('incidents',[]):
        group='focus:'+incident['id'];events=[]
        for directory in incident.get('captures',[]):
            capture=pathlib.Path(directory)
            if capture.parent.resolve()!=(focus/'captures').resolve():continue
            report=capture/'analysis.json'
            if not report.exists():continue
            d=json.loads(report.read_text())
            if d.get('state')!='captured':continue
            eid=group+':capture'
            if eid not in seen:
                events.append(dict(id=eid,kind='pressure_capture',source='pressure-focus',incident=group,
                    bundle=str(capture),last_sample=d.get('last_sample'),pressure_peak=d.get('pressure_peak'),
                    limitation='Ranked counters and stack symbols are evidence for investigation, not causal attribution.'))
            break
        if incident.get('recovered_at') and group+':recovery' not in seen:
            events.append(dict(id=group+':recovery',kind='recovery',source='pressure-focus',incident=group,
                               recovered_at=incident['recovered_at']))
        if events:groups[group]=events
    return groups

def evaluate(root, state, retained=None):
    """New events only. Rotations stay one incident until 30 consecutive quiet samples.

    `retained`, when given, collects every event ID the evidence on disk can
    still produce, so callers know which old IDs deduplication still needs.
    """
    # Retention can remove the first bundle of an active incident. Reuse the
    # original incident ID when a retained bundle or diagnostic already belongs
    # to one; otherwise the oldest remaining bundle looks like a second onset.
    # Ownership is kept per bundle, so it also holds while nothing is delivered.
    seen=set(state.get('acknowledged',[]))|pending_ids(state)
    owners=state.get('bundle_owners',{})
    diagnostic_owner={}
    for event_id in [*state.get('acknowledged',[]),*sorted(pending_ids(state))]:
        incident, separator, checked_at=event_id.partition(':diagnostics:')
        if separator:
            diagnostic_owner.setdefault(checked_at,incident)
    records=[]
    for p in root.glob('episode-*.json'):
        if p.name.endswith('.diagnostics.json'): continue
        d=json.loads(p.read_text())
        if d['started_at'] < state['created_at']: continue
        records.append((d['started_at'],p,d))
    chunks=[]; current=[]; previous=None
    for _,p,d in sorted(records):
        # A sampling gap is unknown coverage, not 30 verified quiet samples.
        if previous is None or previous['recovered']:
            if current: chunks.append(current)
            current=[]
        samples=d.get('samples',[]); quiet=0
        for row in reversed(samples):
            if row.get('collection_health','ok')!='ok':break
            targets=row.get('targets',[])
            if any(t.get('cpu_percent') is None or t['cpu_percent']>=30 for t in targets):break
            quiet+=1
        recovered=quiet>=30
        current.append((p,d,samples,recovered))
        previous=dict(recovered=recovered,last=d.get('last_sample_at',d['started_at']))
    if current: chunks.append(current)
    events=[];state['bundle_owners']={}
    for chunk in chunks:
        group=next((owners[p.stem] for p,_,_,_ in chunk if p.stem in owners),None)
        # A diagnostic retained within this group ties a pruned first bundle
        # back to its acknowledged incident. Prefer the oldest acknowledged ID
        # if a prior relay already emitted an accidental duplicate onset.
        for p,_,_,_ in chunk if group is None else []:
            diag=p.with_suffix('.diagnostics.json')
            if not diag.exists():continue
            checked_at=str(json.loads(diag.read_text()).get('checked_at'))
            if checked_at in diagnostic_owner:
                group=diagnostic_owner[checked_at]
                break
        group=group or chunk[0][0].stem
        for p,d,samples,recovered in chunk:
            state['bundle_owners'][p.stem]=group
            evidence=dict(incident=group,bundle=str(p),last_sample=d.get('last_sample_at'),
                          peak_cpu=max((t.get('cpu_percent') or 0 for row in samples for t in row.get('targets',[])),default=0))
            events.append(dict(id=group+':onset',kind='onset',**evidence))
            diag=p.with_suffix('.diagnostics.json')
            if diag.exists():
                diagnostic=json.loads(diag.read_text())
                capture=diagnostic.get('stack_capture',{})
                events.append(dict(id=group+':diagnostics:'+str(diagnostic.get('checked_at',capture.get('status'))),kind='diagnostics',stack_status=capture.get('status'),**evidence))
            if recovered:events.append(dict(id=group+':recovery',kind='recovery',**evidence))
    # Coalesce onset + diagnostics + recovery found together into one callback per incident.
    grouped={}
    seen_captures={capture_time(eid) for eid in seen}-{''}
    if retained is not None:retained.update(e['id'] for e in events)
    for event in {e['id']:e for e in events}.values():
        if event['id'] in seen:continue
        # An earlier false onset may have accepted this same diagnostic under
        # a rotated bundle ID. Its exact callback must not be queued again.
        if event['kind']=='diagnostics' and capture_time(event['id']) in seen_captures:continue
        grouped.setdefault(event['incident'],[]).append(event)
    return grouped

def still_needed(event_id, retained, captures):
    """Could evidence on disk raise this event again? Pruned bundles cannot."""
    return event_id.startswith(('focus:','health:')) or event_id in retained or capture_time(event_id) in captures

def record(state, groups):
    """Add new events as pending. Only a never-sent entry may still grow."""
    pending=state['pending']
    for incident,events in groups.items():
        key=incident
        while key in pending and pending[key].get('phase')!='prepared':key+=':followup'
        if key in pending:pending[key]['events'].extend(events)
        else:pending[key]=dict(client_id=str(uuid.uuid4()),events=events,phase='prepared')

def archive(root, state, now):
    """Write the full state to a new dated file and prove it before anything shrinks."""
    stamp=re.sub(r'\D','',now.partition('+')[0])
    path=root/f'event-relay.archive-{stamp}.json'
    if path.exists():raise FileExistsError(path)
    # One reused name until verified, so a failing disk cannot collect partial copies.
    draft=root/'event-relay.archive.unverified.json'
    watcher.write_json(draft,state)
    with draft.open() as f:
        os.fsync(f.fileno())
        if json.dumps(json.load(f))!=json.dumps(state):raise ValueError('event relay archive does not match the live state')
    os.replace(draft,path)
    return path

def fold(root, state, now, retained):
    """Replace a never-sent backlog with one summary; True if it did. Sent or uncertain messages are untouched."""
    pending=state['pending']
    old={k:p for k,p in pending.items() if p.get('phase')=='prepared' and 'covers' not in p and k not in HEALTH}
    events=[e for p in old.values() for e in p['events']]
    if len(old)<=FOLD_INCIDENTS and len(events)<=FOLD_EVENTS:return False
    path=archive(root,state,now)
    key=next((k for k,p in pending.items() if 'covers' in p and p.get('phase')=='prepared'),None)
    if key is None:
        key='summary:'+now
        pending[key]=dict(client_id=str(uuid.uuid4()),phase='prepared',covers=[],events=[dict(
            id=key,kind='backlog_summary',incident=key,incidents=0,folded_events=0,distinct_captures=0,
            first_evidence=None,last_evidence=None,peak_cpu=0,worst=[],archives=[],
            limitation='Never-sent incidents folded while delivery was unavailable or behind. Consecutive incident IDs can be one '
                       'continuous incident renamed as retention pruned its first bundle; distinct_captures is the better '
                       'measure. Referenced bundles may already be pruned; the archives keep every event record.')])
    entry=pending[key];summary=entry['events'][0]
    times=[t for e in events for t in (e.get('last_sample'),e.get('recovered_at'),capture_time(e['id']))
           if isinstance(t,str) and re.match(r'\d{4}-',t)]
    times+=[t for t in (summary['first_evidence'],summary['last_evidence']) if t]
    worst=[dict(incident=k,peak_cpu=max((e.get('peak_cpu') or 0 for e in p['events']),default=0),events=len(p['events']),
                last_sample=max((e.get('last_sample') or '' for e in p['events']),default='')) for k,p in old.items()]
    # Renamed incidents share evidence: one entry per distinct peak, earliest first.
    distinct={w['peak_cpu']:w for w in reversed(summary['worst']+sorted(worst,key=lambda w:w['last_sample']))}
    summary.update(incidents=summary['incidents']+len(old),folded_events=summary['folded_events']+len(events),
        distinct_captures=summary['distinct_captures']+len({capture_time(e['id']) for e in events}-{''}),
        first_evidence=min(times,default=None),last_evidence=max(times,default=None),
        worst=sorted(distinct.values(),key=lambda w:w['peak_cpu'],reverse=True)[:5],
        archives=summary['archives']+[str(path)])
    summary['peak_cpu']=max([w['peak_cpu'] for w in summary['worst']],default=0)
    captures={capture_time(eid) for eid in retained}-{''}
    entry['covers']+=[e['id'] for e in events if still_needed(e['id'],retained,captures)]
    for k in old:del pending[k]
    return True

def dispatch(path, key):
    """One Node attempt. `transport` marks a failure that would hit every other message too."""
    try:
        node=subprocess.run(['/bin/sh',str(DISPATCH.parents[1]/'lib/resolve-binary.sh'),'node'],capture_output=True,text=True,timeout=5,check=True).stdout.strip()
        out=subprocess.run([node,str(DISPATCH),str(path),key],capture_output=True,text=True,timeout=25)
        return json.loads(out.stdout)
    except (OSError,subprocess.SubprocessError,ValueError) as error:
        return dict(verified=False,transport=True,error=type(error).__name__)

def transport_failed(state, now, error):
    old=state.get('transport',{});failures=old.get('failures',0)+1
    state['transport']=dict(old,status='backoff',failures=failures,last_error=error,last_failure_at=now,
                            next_attempt_at=later(now,failures,BACKOFF_SECONDS,BACKOFF_CAP))

def settle(state, key, now):
    """Verified in the queue or chat: only now do its events, and any folded into it, count as acknowledged."""
    done=state['pending'].pop(key)
    ids=[e['id'] for e in done['events']]
    delivery=dict(client_id=done['client_id'],queue_id=done.get('queue_id'),incident=key,accepted_at=now,event_ids=ids)
    if 'covers' in done:
        delivery.update({k:done['events'][0][k] for k in ('incidents','folded_events','archives')})
    state['deliveries']=(state.get('deliveries',[])+[delivery])[-1000:]
    state['acknowledged']+=ids+done.get('covers',[])

def deliver(path, state, now, send_one, socket):
    """Bounded attempts; stop at the first transport failure. Returns the current state."""
    pending=state['pending']
    due=[k for k,p in pending.items() if not waiting(p,now,RECONCILE_CAP)]
    if not due or waiting(state.get('transport',{}),now,BACKOFF_CAP):return state
    if not socket.exists():
        transport_failed(state,now,'daemon socket missing')
        return state
    fresh=sorted((k for k in due if pending[k].get('phase')=='prepared'),key=lambda k:'covers' not in pending[k])
    # Uncertain messages go last, least recently tried first, so a stuck one cannot starve the rest.
    uncertain=sorted((k for k in due if pending[k].get('phase')!='prepared'),
                     key=lambda k:pending[k].get('next_attempt_at',''))
    for key in fresh[:MAX_MESSAGES]+uncertain[:MAX_RECONCILE]:
        # Persist message identity BEFORE mutation; the sender then records its
        # phase in this file. Uncertain replies reconcile, never blind replay.
        watcher.write_json(path,state)
        result=send_one(path,key)
        state=json.loads(path.read_text())
        entry=state['pending'][key];entry['result']=result
        if result.get('verified'):settle(state,key,now)
        elif entry.get('phase')!='prepared' or not result.get('transport'):
            entry['attempts']=entry.get('attempts',0)+1
            entry['next_attempt_at']=later(now,entry['attempts'],RECONCILE_SECONDS,RECONCILE_CAP)
        if result.get('transport') and not result.get('verified'):
            transport_failed(state,now,str(result.get('error'))[:200])
            break
        state['transport']=dict(status='ok',failures=0,last_success_at=now)
    return state

def run(root=ROOT, send=True, send_one=dispatch, socket=None):
    root.mkdir(parents=True,exist_ok=True)
    with (root/'event-relay.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        path=root/'event-relay.json'
        state=json.loads(path.read_text()) if path.exists() else dict(created_at=BASELINE,acknowledged=[],pending={})
        now=watcher.monitor.now();state['checked_at']=now
        status=json.loads((root/'status.json').read_text())
        age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(status['timestamp'])).total_seconds()
        state['watcher_health']='healthy' if age<15 and status.get('collection_health')=='ok' else 'stale or degraded'
        retained=set()
        groups=evaluate(root,state,retained)
        groups.update(focus_events(root,state))
        if state['watcher_health']!='healthy' and 'health:failure' not in set(state['acknowledged'])|pending_ids(state):
            groups['health']=[dict(id='health:failure',kind='monitoring_failure',incident='health')]
        if state['watcher_health']=='healthy' and 'health:failure' in state['acknowledged']:
            state['acknowledged'].remove('health:failure')
        # A prepared health alert has never reached queue/add. If health recovered,
        # retain its identity in history but do not deliver a stale startup warning.
        # Submitting/accepted/uncertain identities must still reconcile unchanged.
        for incident,pending in list(state['pending'].items()):
            health=state.get('focus_health') if incident=='focus:health' else state['watcher_health'] if incident=='health' else None
            if health=='healthy' and pending.get('phase')=='prepared' and all(e.get('kind')=='monitoring_failure' for e in pending['events']):
                state.setdefault('resolved_without_send',[]).append(dict(client_id=pending['client_id'],incident=incident,
                    resolved_at=now,reason='health recovered before any queue submission'))
                state['resolved_without_send']=state['resolved_without_send'][-1000:]
                del state['pending'][incident]
        record(state,groups)
        if fold(root,state,now,retained):watcher.write_json(path,state)
        state['new_event_groups']=len(state['pending'])
        if send:state=deliver(path,state,now,send_one,socket or daemon_socket())
        # Keep the last 1000 IDs plus any the evidence on disk could raise again.
        captures={capture_time(eid) for eid in retained}-{''}
        ids=list(dict.fromkeys(state['acknowledged']));recent=len(ids)-1000
        state['acknowledged']=[eid for i,eid in enumerate(ids) if i>=recent or still_needed(eid,retained,captures)]
        for entry in state['pending'].values():
            if 'covers' in entry:entry['covers']=[eid for eid in entry['covers'] if still_needed(eid,retained,captures)]
        receipt_health(root,state)
        watcher.write_json(path,state)
        return state

if __name__=='__main__':
    final=run()
    print(json.dumps({k:final.get(k) for k in ('checked_at','watcher_health','focus_health','delivery_health','transport')}))
