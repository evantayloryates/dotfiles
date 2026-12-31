import datetime as dt,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import btle_events as e
class RelayTests(unittest.TestCase):
 def test_queue_acceptance_is_distinct_from_exact_chat_receipt(self):
  with tempfile.TemporaryDirectory() as f:
   root=Path(f)/'btle';root.mkdir();(Path(f)/'focus').mkdir()
   state={'deliveries':[dict(client_id='exact-a',queue_id='queue-a'),dict(client_id='exact-b',queue_id='queue-b')],
          'pending':{'other':dict(client_id='exact-c')}}
   e.receipt_health(root,state)
   self.assertEqual(state['delivery_health']['unverified'],2)
   e.watcher.write_json(root/'event-receipts.json',dict(receipts=[dict(clientUserMessageId='exact-a',received_at='now'),
       dict(clientUserMessageId='other-id',received_at='now')]))
   e.receipt_health(root,state)
   self.assertEqual(state['delivery_health']['received'],1)
   self.assertEqual(state['delivery_health']['pending'],1)
   self.assertEqual(state['deliveries'][1]['receipt_status'],'not_verified')
 def test_recovered_prepared_health_is_retained_without_send_but_uncertain_is_not_cancelled(self):
  with tempfile.TemporaryDirectory() as f:
   r=Path(f);status=r/'status.json';path=r/'event-relay.json'
   def run(phase):
    e.watcher.write_json(status,dict(timestamp=e.watcher.monitor.now(),collection_health='ok'))
    e.watcher.write_json(path,dict(created_at=e.BASELINE,acknowledged=[],pending={'health':dict(client_id='fixture',phase=phase,events=[dict(kind='monitoring_failure')])}))
    return e.run(r,send=False)
   state=run('prepared');self.assertEqual(state['pending'],{});self.assertEqual(state['resolved_without_send'][0]['client_id'],'fixture')
   state=run('submitting');self.assertEqual(state['pending']['health']['client_id'],'fixture')
 def test_idle_rotation_recovery_dedup(self):
  with tempfile.TemporaryDirectory() as f:
   r=Path(f);s={'created_at':e.BASELINE,'acknowledged':[]}
   self.assertEqual(e.evaluate(r,s),{})
   def episode(name,start,last,cpus):
    (r/name).write_text(json.dumps(dict(started_at=start,last_sample_at=last,samples=[{'targets':[{'cpu_percent':c}]} for c in cpus])))
   episode('episode-a.json','2026-10-11T20:00:00+00:00','2026-10-11T20:05:00+00:00',[99]*40)
   episode('episode-b.json','2026-10-11T20:05:05+00:00','2026-10-11T20:06:00+00:00',[99]*10+[0]*30)
   groups=e.evaluate(r,s);self.assertEqual(len(groups),1);events=next(iter(groups.values()));self.assertEqual({v['kind'] for v in events},{'onset','recovery'})
   s['acknowledged']=[x['id'] for x in events];self.assertEqual(e.evaluate(r,s),{})
   episode('episode-c.json','2026-10-11T20:07:00+00:00','2026-10-11T20:07:30+00:00',[99]*30)
   self.assertEqual(len(e.evaluate(r,s)),1)
 def test_pruned_first_bundle_keeps_acknowledged_incident_id(self):
  with tempfile.TemporaryDirectory() as f:
   r=Path(f)
   def episode(name,start,last,checked_at=None):
    p=r/name
    p.write_text(json.dumps(dict(started_at=start,last_sample_at=last,
                                 samples=[{'targets':[{'cpu_percent':99}]}])))
    if checked_at:p.with_suffix('.diagnostics.json').write_text(json.dumps(dict(checked_at=checked_at,stack_capture=dict(status='ok'))))
    return p
   first=episode('episode-first.json','2026-10-11T20:00:00+00:00','2026-10-11T20:05:00+00:00')
   episode('episode-second.json','2026-10-11T20:05:05+00:00','2026-10-11T20:10:00+00:00','2026-10-11T20:05:05+00:00')
   s={'created_at':e.BASELINE,'acknowledged':['episode-first:onset','episode-first:diagnostics:2026-10-11T20:05:05+00:00']}
   self.assertEqual(e.evaluate(r,s),{})
   first.unlink()
   # A previous relay version may already have accepted a duplicate onset.
   s['acknowledged']+=['episode-second:onset','episode-second:diagnostics:2026-10-11T20:05:05+00:00']
   self.assertEqual(e.evaluate(r,s),{})
   episode('episode-third.json','2026-10-11T20:10:05+00:00','2026-10-11T20:15:00+00:00','2026-10-11T20:10:05+00:00')
   groups=e.evaluate(r,s)
   self.assertEqual(list(groups),['episode-first'])
   self.assertEqual([x['id'] for x in groups['episode-first']],['episode-first:diagnostics:2026-10-11T20:10:05+00:00'])
 def test_sampling_gap_and_timeout_do_not_create_new_onset_or_replay_diagnostic(self):
  with tempfile.TemporaryDirectory() as f:
   r=Path(f)
   def episode(name,start,last,checked_at,rows):
    p=r/name
    p.write_text(json.dumps(dict(started_at=start,last_sample_at=last,samples=rows)))
    p.with_suffix('.diagnostics.json').write_text(json.dumps(dict(checked_at=checked_at,stack_capture=dict(status='timeout'))))
   hot=lambda:dict(collection_health='ok',targets=[dict(pid=86841,cpu_percent=99)])
   timeout=lambda:dict(collection_health='timeout',targets=[])
   episode('episode-first.json','2026-10-11T20:00:00+00:00','2026-10-11T20:05:00+00:00','first-check',[hot()]*40)
   episode('episode-second.json','2026-10-11T20:06:00+00:00','2026-10-11T20:07:00+00:00','second-check',[hot()]*10+[timeout()]*30)
   s={'created_at':e.BASELINE,'acknowledged':['episode-first:onset','episode-first:diagnostics:first-check',
      'episode-second:onset','episode-second:diagnostics:second-check']}
   self.assertEqual(e.evaluate(r,s),{})
   episode('episode-third.json','2026-10-11T20:08:00+00:00','2026-10-11T20:09:00+00:00','third-check',[hot()]*10)
   self.assertEqual(list(e.evaluate(r,s)),['episode-first'])
   self.assertEqual([x['id'] for x in e.evaluate(r,s)['episode-first']],['episode-first:diagnostics:third-check'])

class DeliveryTests(unittest.TestCase):
    """Delivery with a temporary root and a fake sender; nothing reaches Codex."""
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'btle';self.root.mkdir()
        self.path=self.root/'event-relay.json'
        self.socket=Path(temp.name)/'socket';self.socket.touch()
        self.sent=[]

    def incident(self,name,phase='prepared',peak=90,**extra):
        events=[dict(id=name+':onset',kind='onset',incident=name,bundle='gone',last_sample='2026-12-11T20:00:00+00:00',peak_cpu=peak),
                dict(id=name+':diagnostics:2026-12-11T19:00:00+00:00',kind='diagnostics',incident=name,bundle='gone',
                     last_sample='2026-12-11T20:00:00+00:00',peak_cpu=peak)]
        return dict(client_id='id-'+name,events=events,phase=phase,**extra)

    def seed(self,prepared=0,uncertain=0,**extra):
        pending={f'episode-{i:04}':self.incident(f'episode-{i:04}',peak=50+i) for i in range(prepared)}
        pending.update({f'uncertain-{i}':self.incident(f'uncertain-{i}','submitting') for i in range(uncertain)})
        e.watcher.write_json(self.path,dict(created_at=e.BASELINE,acknowledged=[],pending=pending,**extra))

    def episode(self,name,started,checked_at=None,cpus=(99,)):
        p=self.root/f'episode-{name}.json'
        p.write_text(json.dumps(dict(started_at=started,last_sample_at=started,samples=[{'targets':[{'cpu_percent':c}]} for c in cpus])))
        if checked_at:p.with_suffix('.diagnostics.json').write_text(json.dumps(dict(checked_at=checked_at,stack_capture=dict(status='ok'))))
        return p

    def sender(self,reply):
        """Like the real one: reads the persisted identity, records its phase, then answers."""
        def send(path,key):
            disk=json.loads(path.read_text());entry=disk['pending'][key]
            self.sent.append((key,entry['client_id'],entry['phase']))
            answer=reply(key,entry)
            if answer.get('verified'):entry.update(phase='accepted',queue_id='queue-'+key)
            path.write_text(json.dumps(disk))
            return answer
        return send

    def run_relay(self,reply=lambda key,entry:dict(verified=True),at=None,socket=None):
        now=at or e.watcher.monitor.now()
        e.watcher.write_json(self.root/'status.json',dict(timestamp=e.watcher.monitor.now(),collection_health='ok'))
        with patch.object(e.watcher.monitor,'now',return_value=now):
            return e.run(self.root,send_one=self.sender(reply),socket=socket or self.socket)

    down=staticmethod(lambda key,entry:dict(verified=False,transport=True,error='daemon unavailable'))
    lost=staticmethod(lambda key,entry:dict(verified=False,transport=False,error='Uncertain prior submission'))

    def test_first_transport_failure_stops_the_pass(self):
        self.seed(prepared=3,uncertain=20)
        before=json.loads(self.path.read_text())['pending']
        state=self.run_relay(self.down)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(state['transport']['status'],'backoff')
        tried=self.sent[0][0]
        self.assertEqual({k:p for k,p in state['pending'].items() if k!=tried},{k:p for k,p in before.items() if k!=tried})

    def test_missing_or_dangling_socket_spawns_nothing(self):
        dangling=self.root/'dangling';dangling.symlink_to(self.root/'gone')
        for socket in (self.root/'absent',dangling):
            self.seed(prepared=50,uncertain=2)
            e.watcher.write_json(self.root/'status.json',dict(timestamp=e.watcher.monitor.now(),collection_health='ok'))
            with patch.object(e.subprocess,'run',side_effect=AssertionError('spawned')) as spawn:
                state=e.run(self.root,socket=socket)
            spawn.assert_not_called()
            self.assertEqual(state['transport']['last_error'],'daemon socket missing')
            self.assertEqual(state['delivery_health']['transport'],'backoff')

    def test_sender_crash_is_a_transport_failure(self):
        for error in (e.subprocess.TimeoutExpired('node',25),e.subprocess.CalledProcessError(1,'sh'),OSError()):
            with patch.object(e.subprocess,'run',side_effect=error):
                self.assertTrue(e.dispatch(self.path,'x')['transport'])

    def test_backoff_persists_grows_caps_and_resets(self):
        self.seed(prepared=1)
        clock=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc);delays=[]
        for n in range(8):
            state=self.run_relay(self.down,at=clock.isoformat())
            self.assertEqual(len(self.sent),n+1)
            due=dt.datetime.fromisoformat(state['transport']['next_attempt_at'])
            delays.append((due-clock).total_seconds())
            # A later process reads the delay from disk, tries nothing, but still does its bookkeeping.
            early=(due-dt.timedelta(seconds=1)).isoformat()
            self.episode(f'new-{n}','2026-12-20T00:00:00+00:00',cpus=[0]*30)
            state=self.run_relay(self.down,at=early)
            self.assertEqual(len(self.sent),n+1)
            self.assertEqual(state['checked_at'],early)
            clock=due
        self.assertEqual(delays,[600,1200,2400,4800,9600,14400,14400,14400])
        self.assertIn('episode-new-0:onset',e.pending_ids(state))
        state=self.run_relay(at=clock.isoformat())
        self.assertEqual((state['transport']['status'],state['transport']['failures']),('ok',0))
        self.assertNotIn('next_attempt_at',state['transport'])

    def test_clock_moving_back_cannot_extend_backoff(self):
        self.seed(prepared=1,transport=dict(status='backoff',failures=2,next_attempt_at='2030-01-01T00:00:00+00:00'))
        self.run_relay(at='2027-01-01T00:00:00+00:00')
        self.assertEqual(len(self.sent),1)

    def test_backlog_becomes_one_summary(self):
        self.seed(prepared=700)
        state=self.run_relay()
        self.assertEqual(len(self.sent),1)
        self.assertEqual(state['pending'],{})
        self.assertEqual(state['deliveries'][0]['incidents'],700)
        self.assertEqual(self.run_relay()['pending'],{})
        self.assertEqual(len(self.sent),1)

    def test_summary_contents_and_verified_archive_before_shrink(self):
        self.seed(prepared=700,uncertain=2)
        original=json.loads(self.path.read_text())
        original['pending']['episode-0000']=self.incident('episode-0000',peak=749)  # Same spike under another ID.
        self.path.write_text(json.dumps(original));seen=[];real=e.watcher.write_json
        def write(path,value):
            if path==self.path and len(value['pending'])<702:
                archives=list(self.root.glob('event-relay.archive-*.json'))
                seen.append(len(json.loads(archives[0].read_text())['pending']))
            real(path,value)
        with patch.object(e.watcher,'write_json',side_effect=write):state=self.run_relay(self.down)
        self.assertEqual(seen[0],702)
        archive,=self.root.glob('event-relay.archive-*.json')
        self.assertEqual(json.loads(archive.read_text())['pending'],original['pending'])
        key,=[k for k in state['pending'] if k.startswith('summary:')]
        event,=state['pending'][key]['events']
        self.assertEqual((event['incidents'],event['folded_events'],event['distinct_captures'],event['peak_cpu']),(700,1400,1,749))
        self.assertEqual((event['first_evidence'],event['last_evidence']),('2026-12-11T19:00:00+00:00','2026-12-11T20:00:00+00:00'))
        self.assertEqual([w['peak_cpu'] for w in event['worst']],[749,748,747,746,745])
        self.assertEqual(event['archives'],[str(archive)])
        self.assertEqual((state['delivery_health']['pending'],state['delivery_health']['summarized_incidents']),(3,700))
        self.assertLess(self.path.stat().st_size,20000)

    def test_failed_archive_leaves_live_state_alone(self):
        self.seed(prepared=50);before=self.path.read_bytes()
        with patch.object(e.json,'load',return_value={}),self.assertRaises(ValueError):self.run_relay()
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(self.sent,[])
        self.assertEqual(list(self.root.glob('event-relay.archive-*')),[])

    def test_later_backlog_joins_the_unsent_summary_but_never_a_sent_one(self):
        self.seed(prepared=10);state=self.run_relay(self.down)
        state['pending'].update({f'more-{i}':self.incident(f'more-{i}') for i in range(5)})
        self.path.write_text(json.dumps(state));state=self.run_relay(self.down)
        (key,entry),=state['pending'].items()
        self.assertEqual((entry['events'][0]['incidents'],len(entry['events'][0]['archives'])),(15,2))
        entry['phase']='submitting'
        state['pending'].update({f'last-{i}':self.incident(f'last-{i}') for i in range(5)})
        self.path.write_text(json.dumps(state));state=self.run_relay(self.down)
        self.assertEqual(state['pending'][key]['events'],entry['events'])
        self.assertEqual(len(state['pending']),2)

    def test_messages_per_pass_are_bounded(self):
        self.seed(prepared=3,uncertain=14)
        self.run_relay(lambda key,entry:dict(verified=True) if entry['phase']=='prepared' else self.lost(key,entry))
        self.assertEqual(sum(phase=='prepared' for _,_,phase in self.sent),3)
        self.assertEqual(sum(phase!='prepared' for _,_,phase in self.sent),e.MAX_RECONCILE)

    def test_uncertain_is_only_reconciled_by_its_id_and_blocks_nobody(self):
        self.seed(prepared=1,uncertain=5)
        clock=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)
        reply=lambda key,entry:self.lost(key,entry) if key.startswith('uncertain') else dict(verified=True)
        for n in range(3):state=self.run_relay(reply,at=(clock+dt.timedelta(minutes=5*n)).isoformat())
        tried=[s for s in self.sent if s[0].startswith('uncertain')]
        # Each looked up once, under its original ID, then left alone for an hour.
        self.assertEqual(sorted(tried),[(f'uncertain-{i}',f'id-uncertain-{i}','submitting') for i in range(5)])
        self.assertEqual(self.sent[0][0],'episode-0000')
        self.assertEqual({p['phase'] for p in state['pending'].values()},{'submitting'})
        self.assertEqual(len(state['pending']),5)
        self.assertEqual(state['transport']['status'],'ok')
        state=self.run_relay(at=(clock+dt.timedelta(hours=3)).isoformat())
        self.assertEqual(len(state['pending']),2)

    def test_summary_acknowledges_folded_events_only_when_verified(self):
        for n in range(5):self.episode(f'2026122{n}','2026-12-2%dT00:00:00+00:00'%n,f'2026-12-2{n}T00:00:01+00:00',cpus=[99]+[0]*30)
        self.seed()
        state=self.run_relay(self.down)
        self.assertEqual(len(state['pending']),1)
        self.assertEqual(state['acknowledged'],[])
        # Waiting: known, so not raised again, yet not acknowledged either.
        self.assertEqual(e.evaluate(self.root,state),{})
        later=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=1)).isoformat()
        state=self.run_relay(at=later)
        self.assertEqual(state['pending'],{})
        self.assertEqual(len(state['acknowledged']),16)
        # A thousand newer IDs must not push out IDs the bundles on disk can still raise.
        state['acknowledged']+=[f'old-{i}:onset' for i in range(1500)]
        self.path.write_text(json.dumps(state));sent=len(self.sent)
        state=self.run_relay(at=later)
        self.assertEqual(len(state['acknowledged']),1000+15)
        self.assertEqual((state['pending'],len(self.sent)),({},sent))

    def test_pruning_during_an_outage_does_not_rename_the_incident(self):
        self.seed();bundles=[]
        for n in range(12):
            bundles.append(self.episode(f'{n:02}',f'2026-12-20T00:{n:02}:00+00:00',f'2026-12-20T00:{n:02}:01+00:00' if n%2==0 else None))
            if len(bundles)>3:
                old=bundles.pop(0);old.unlink();diag=old.with_suffix('.diagnostics.json')
                if diag.exists():diag.unlink()
            state=self.run_relay(self.down)
        (key,entry),=state['pending'].items()
        self.assertEqual(key,'episode-00')
        self.assertEqual([x['kind'] for x in entry['events']],['onset']+['diagnostics']*6)
        self.assertEqual(len(state['bundle_owners']),3)

    def test_new_events_beside_an_uncertain_message_get_their_own_entry(self):
        self.seed(uncertain=1);state=json.loads(self.path.read_text());before=dict(state['pending'])
        e.record(state,{'uncertain-0':[dict(id='uncertain-0:recovery')]})
        self.assertEqual(state['pending']['uncertain-0'],before['uncertain-0'])
        self.assertEqual(state['pending']['uncertain-0:followup']['events'],[dict(id='uncertain-0:recovery')])

    def test_state_writes_are_bounded(self):
        real=e.watcher.write_json;writes=[]
        def write(path,value):writes.append(path.name);real(path,value)
        def count(**kw):
            del writes[:]
            with patch.object(e.watcher,'write_json',side_effect=write):self.run_relay(**kw)
            return writes.count('event-relay.json')
        self.seed(prepared=700,uncertain=14)
        self.assertEqual(count(socket=self.root/'absent'),2)    # Folding, then the pass itself.
        self.assertEqual(count(socket=self.root/'absent'),1)
        self.seed(prepared=700,uncertain=14)
        self.assertLessEqual(count(),2+1+e.MAX_RECONCILE)       # One more before each attempt.

if __name__=='__main__':unittest.main()
