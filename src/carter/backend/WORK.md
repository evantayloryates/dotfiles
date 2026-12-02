# Inframe Carter v0 — active implementation

Authorized 2026-12-01: all image operations stubbed. Implement and smoke test
safe dev hot reload next to production; initial and follow-up production deploy;
source-owned overlap/retention controls, including A+B→A+C. Preserve Plex and
all other existing production services. Fix both repos as needed.

Ownership: dotfiles generic machine runtime/lifecycle; yates.live app declaration,
stub payload, consumer and deployment lock. Worktree
`/Users/taylor/src/github/yates.live-carter-v0`, branch `ety/carter-inframe-v0`,
base `e30cef2770ce3f555a0998564cad092152615c6a`. Canonical yates.live contains
other clients' Inframe/Kate work and must remain untouched.

Chosen defaults: 24-hour overlap, two retained minor-version lines, five-minute
superseded-patch grace, explicit retained version overrides. Separately permit
bounded draining/candidate workers so active requests never force a deploy wait.
A capacity refusal must preserve existing services. Exact component fingerprints
pin consumers; unchanged unrelated commits do not restart Carter code.

Steps:
1. Policy/journal tests: A0.1→B0.2→C0.2.1, overrides, leases/inflight drain,
   capacity, rollback and stale generations, rejected/failed candidates.
2. Fixed launchd worker + app-owned stub response module, immutable production
   bundles and isolated explicit development session with live module reload.
3. Machine service polls exact passing master CI using installed GitHub App,
   fetches approved source bytes, verifies immutable fingerprints, prepares and
   activates first deployment without an existing app process.
4. Scoped authenticated private ingress; Railway consumer retains normal Pics
   identity/grants. No actual photo access or processing; no public Carter port.
5. Exact-revision CI/release and live first/follow-up deployment checks; local
   and Carter smoke evidence; preserve original Plex630/caffeinate618 processes.

Initial baseline (superseded by checkpoints below): the CI collector was live,
with no application supervisor yet installed. The v0 backend and narrow tailnet
route are now installed and first-deploy proof is recorded below.
Runtime credentials must use the shared broker for provisioning; no laptop/1P
runtime dependency. Generic build/sandbox expansion beyond trusted stub code
is separate work. No reboot is needed for this task.


## Checkpoint 2026-12-01 18:20 Eastern

- Generic backend installed as `com.taylor.carter-backend`, root/source under
  `/Users/taylor/Library/Application Support/carter-backend`. Private loopback and
  tailnet100.86.45.87:8443 only; no public/LAN listener. Admin is same-uid Unix socket.
- Carter initial tests9 policy/11 auth+source/9 launchd lifecycle passed; local
  lifecycle expanded to13 (lease clamp, worker SIGKILL, capacity and high-water).
- Dev session PID24803 responds; initial prod was independently empty.
- Dedicated Pics/prod token broker-escrowed, reference only in credential.json.
  Carter stores only its hash; two Railway variables staged with --skip-deploys.
- Personal Tailscale policy saved/reopened: existing media-gateway grant adds only
  tcp8443; existing Plex/SSH/VNC/other-device behavior preserved. Before/proposed
  snapshots are in network/. Private live auth probe passed all5 cases.
- yates.live PR49 head ed908a7 passed selected CI46767678072 and Docker build
  sha256:6b9af7b7aee6bb4084f75b4492081c289a4810a057066e73137e05e130a12121.
  Image health200, exact backend fingerprint af119cd47a7edea0b518e3dfb6586876c2c829e409963aeb18ae68a63dab8388.
- PR49 merged e98f622d64333263069f92257f8a41f36f7b6c5a, identical source tree.
  Exact trunk CI46768138167 was running; Railway deployment2a1aa744-43cd-408e-8ee8-c3c268d0c821 WAITING at last read.
- Next: verify exact trunk CI, first automatic Carter prod bootstrap and Railway
  handshake; actual dev watch beside prod; then B0.2.0 and C0.2.1 trunk releases
  with measured overlap/retention. A+C must remain, B retire after configured
  short patch grace, in-flight work drain. Keep final defaults long.
- Existing Plex630 and caffeinate618 must remain unchanged; no photo access.
- Initial task browser tabs were failed/cancelled OAuth and personal Tailscale
  policy. Final inventory has neither URL; no remaining task tab to close. The
  current t28 is unrelated user Notion content and was left untouched.
- Bootstrap source staging path in /tmp/carter-backend-stage.json; remove only
  that task-owned Carter temp directory after final install/tests. Local Docker
  test container stopped/auto-removed; new image retained during verification.

## Handoff and first production evidence

- A0.1.0 automatically bootstrapped from merged master e98f622, exact passing
  CI46768138167: bundle af119cd4…, prod PID25101. Railway2a1aa744… is SUCCESS
  at that exact SHA; safe startup log proves its authenticated stub call to Carter.
- Real SSH watch changed/restored the response, rejected invalid Python and kept
  dev PID24803 and prod PID25101. No real photos/media were used.
- Found slow-build retirement edge; added candidate/serving handoff, scoped
  renewal/release, concurrent reservation coalescing and last-serving retention
  across partitions. A public nonsecret fingerprint header confirms the actual
  routed gateway before allowing the new serving pointer; stale signals denied.
- Updated Carter runtime passed9 policy/11 auth+source/15 real launchd lifecycle
  tests. Controller SIGKILL recovered PID25559→25716, workers unchanged; native
  Plex630/run1 and caffeinate618/run1 unchanged. Evidence files linked in README.
- yates.live B0.2.0 PR50 at f5430c6; selected CI46770139705 and exact local image
  are in progress. Next: verify B serving handoff, release C0.2.1 with5s patch
  grace, observe B preserved during build then retired only after real handoff.

## Release B queued

PR50 final head8046fed passed selected CI46770494806. Exact candidate image
sha256:9b554ceade3a6ec400c4888e946b7027b37c06912e520de33b151f6f2ce2e652
built, matched the source-owned0.2.0 lock and gateway file hash, and returned
packaged health200. Merged master c37578af534e9abbfe21517e6ea627d8e883175d
has the identical tested tree. Automatic trunk CI/Railway/Carter observation is
running; C is prepared separately but must not merge until B serves. Dev watcher
was stopped and explicit dev-stop verified no ready dev worker; prodA unchanged.
The updated idempotent installer returned changed=false on the installed Mac.

## B serving; C ready to merge

B c37578a passed trunk CI46770859642. Railway a1b400c3-4a60-4974-9f75-e6afc57f5fe3
is SUCCESS; public shell header matches cfd45599… and safe gateway log records
serving=true, version0.2.0. Carter independently marked B serving. Active gateway
lease renews; observed at1796168238, expires1796168357. A PID25101 and B PID26260
remain ready through controller source update. Status now exposes scoped lease
counts/expiry and observation time, with no request IDs or credentials. Final
Carter source tests again passed9/11/15.

C PR51 exact2124f60 passed selected CI46770926809 (Pics only, iOS/shared skipped).
Exact candidate image sha256:69207ee79aeb7b477593cfae4d0a58e65c6edf093000c22b7d798f39c170247e
contains the0.2.1 lock daf75184… and returned packaged health200. C overrides
patch_overlap_seconds=5; previous-line overlap remains86400. No app/source
changes remain uncommitted in the isolated yates worktree.

## C release in progress

PR51 merged a966a55ae3e10c1e2b99e8766182e1ba7a34aa08; merged tree35fc673f…
exactly matches the tested candidate. Trunk CI46771553966 and Railway are being
observed. The watcher must see B still ready past its5s deadline while serving,
then C serving with B stopped before declaring A+C complete. No further app
source edits are planned unless that live test reveals an edge.

## Completed live v0 rollout

- C a966a55ae3e10c1e2b99e8766182e1ba7a34aa08 passed exact trunk required
  CI46771553966. Railway1b297d0d-0eeb-4aa0-9525-e0f75fd5fa99 is SUCCESS.
  Public Pics header and safe gateway serving=true stub log match daf75184….
- B remained ready and renewing at least109 seconds beyond its5s admission
  cutoff while C built. After the public C handoff, B's lease drained and its
  launchd worker stopped. Final A0.1.0 PID25101 and C0.2.1 PID26867 both return
  authenticated200 stub responses; new B admission returns503. A's configured
  window ends2026-12-02 18:39:04 Eastern; C is the current/serving version.
- Scope override400, network deploy403, invalid machine credential401. Public
  Pics Carter API denies anonymous requests403; shared health and all checked
  human apps200, Plex identity anonymous401. No photos or Adult content accessed.
- Additional restart test first reproduced a leased-old-version restoration
  failure, then passed after fixing restore to honor unexpired admitted leases.
  Final suites:9 policy/11 source+auth/16 actual launchd lifecycle tests passed
  locally and on Carter. No fixture pass is labeled live deployment proof.
- Final real controller SIGKILL recovered27381→27429, preserving A/C worker
  identities, serving pointer and lease journal. Plex630/run1 and caffeinate618/run1
  stayed unchanged throughout. Production Plex setup was not modified.
- Dev watcher/job and all isolated test jobs/containers stopped. Temporary Carter
  bootstrap source removed after installed-runtime hash verification. No task
  browser page remains; unrelated user tabs preserved. Local B/C build images
  are retained as task-owned verification artifacts; the isolated yates worktree
  is retained for the next backend iteration. No plaintext credentials persisted.
- All processing remains deliberately stubbed. No new cold-boot test, malicious
  code sandbox, real-image resource policy, migration or durable queue is claimed.
  App source/declaration are merged in yates.live; generic host runtime and this
  evidence are published through dotfiles' serialized publisher.

## 2026-12-02 experimental processing capability preparation

Local source now supports explicitly declared schema2/job-ticket-v1 bundles,
hashing every flat Python/Swift file while keeping schema1 fingerprints intact.
Only a small opaque job ticket is acknowledged; active background job IDs/counts
participate in health/drain. No generic build hooks, app DB secrets or photo bytes
were added to Carter ingress. Application processing remains owned by yates.live.

Schema2 development edits prepare a separate immutable dev version and let active
work drain. Schema1 same-process hot reload remains supported. Private development
context is passed from a0600 JSON file over the existing same-user admin socket;
only HTTPS tailnet origins and a bounded dev token are accepted. Context never
appears in status; changing it on a running identical bundle requires dev-stop.
Renewal cannot extend development admission beyond its TTL. Local synthetic suite
passes40 policy/auth/real-launchd checks, including both-protocol adoption, active
job drain, context-change denial and production-process preservation.

This is LOCAL preparation, not installed Carter capability or live photo processing.
The native Plex setup, existing production app workers and collector are untouched.
PE implementation review and app integration remain before activation. Do not infer
the new job ledger/native helper/UploadThing probes are an end-to-end beta release.

### Reviewed runtime installed alongside unchanged production

Foundation review approved exact generic host`db9683d` and app`a5fd1a6`.
The exact host files were transferred to a task-owned temporary directory on
Carter, where all40 policy/auth/real-launchd tests passed on native Python3.9.
The idempotent installer updated only generic runtime files/controller; independent
production Pics workers25101/26867, current/serving fingerprint`daf75184…`, Plex834
and caffeinate618 were identical before/after. Installed source hashes matched the
reviewed files. Temporary source/tests and test launchd jobs were removed.

Schema2 is now an installed host capability, but the production app declaration
remains schema1. Real photo processing is still isolated development work. The
Python buffered-stdin shutdown regression and exited-runner orphan were fixed
in app-owned source;9 local fault cases pass with explicit exit-code assertions.
No Plex setting or private media was changed.

App-owned follow-on at yates.live development`060bc46` now has real synthetic
private HTTPS/job-ticket/UploadThing/Carter/final-gallery/search evidence,
55 local tests/9 disposable-schema DB cases and a physical Debug launch pass.
The app's `docs/experimental-processing-v1.md` owns details and next steps.
Actual native original transfer awaits Taylor's dev-storage budget/isolation choice.
No production processing declaration/feature, database migration or Plex setting
was changed. Current/serving remains`daf75184…`; task schema2 dev is stopped.

### 2026-12-02 09:11 ET — requested clean pause

Taylor explicitly paused before release. App-owned candidate8de8b61/PR60 is open
with no auto-merge; final integrated PE review approved, exact-head CI46899460686
already queued/running. Physical real-Clerk iPhone synthetic encrypted upload,
app restart recovery, Carter OCR/visual analysis, optimized gallery/search and
fixture deletion passed; no Photos assets read. Dedicated free yates.live-dev
UploadThing app/credential is provisioned; production stays private. App checkpoint
`apps/pics/docs/experimental-processing-v1.md` in yates.live-carter-v0 owns detail.

Only additive production migration008 was applied/read back (photo count unchanged).
Production admission remains off, gatewayf50d184 and Carter schema1daf75184… remain
serving; no beta12 upload, merge, new production worker or Plex mutation. Temporary
schema2 dev worker,10551, contexts and phone schemas removed; normal10550/Debug
preserved, phone Home, XCTest keepaliveOFF for pause. Four synthetic dev objects
observed absent; repeat own reservations after writer deadlines on resume.

No polling, automatic deployment or resumption armed. Resume only on Taylor's cue:
FIRST enable/verify iPhone keepalive, then read PR60 exact CI/trunk drift and follow
app's staged reader/admission rollout, live tests and TestFlight12 delivery. Retain
new reader after any per-photo-key writes. No runtime source changed in dotfiles.

### 2026-12-02 — InFrame0.3.0 production capability delivered

Taylor resumed. App PR60 merged exact9e98a9f; required trunk46912498834 passed.
The unattended collector automatically started schema2/job-ticket-v1 bundle
15478fff29135ac656cdd800950508c71a2ff1abe6200a2f28954c1b74d380c8, version0.3.0,
PID77292, while the previous serving worker remained protected. Public app bundle,
resolved readiness and Carter serving pointer agreed before admission activation.
After compatible-reader cutover and old-reader retirement, Railway47164ee0 enabled
opt-in processing. A generated real production job completed in16,756ms; gateway
claim/plan/commit200, optimized integrity/OCR search, invalid capability, actual
synthetic grant revocation and visual withdrawal passed. This was server-seeded
synthetic intake, not a real Clerk phone upload. App ledger owns full detail.

Production fixture rows/final objects removed; three staging objects observed
absent after writer deadlines, anonymous independent cleanup remains deliberately
unsettled. Exact Carter fixture temporary directory/process receipts absent.
Previous0.1.0/0.2.0/0.2.1 workers retired automatically after their leases/grace;
0.3.0 remains active, Plex834 unchanged. No native Plex settings/media touched.

TestFlight0.1.0(12) is processed, assigned only to existing Internal(1), installed
and inventoried on Taylor's phone. Signed-in gallery, submitted empty search and
three enabled/off Settings controls verified; preferences unchanged. Keepalive
READY and left enabled, phone left in InFrame Settings. No new test runner/dev
service/context/10551 remains. Normal10550 and Debug app preserved.

A final disposable-DB backlog test exposed old absence rechecks starving fresh
cleanup; app follow-up42b7c58/PR61 corrects only queue selection. PE approved,
focused59/DB10 pass; exact CI/delivery being finished by the owning app. Carter
bundle/source/PID stay unchanged for this gateway-only correction. Final app
checkpoint will record the follow-up deployment. Rollback always retains the
new reader and keys, disabling only admission. Personal PostHog query evidence
remains limited by the required ZDR route, not bypassed through another account.

Final app follow-up PR61 merged50caeb4, exact trunk46917139652 passed; active Railway
3b034d7f-7de6-4d4c-9946-21d729958162 SUCCESS and prior runtime REMOVED. Actual deployed
sweeper rechecked all three own expired receipts, absence verified and settlement
still honestly pending. All nine human hosts200; Carter bundle/PID77292 unchanged,
Plex834 unchanged. Installed TestFlight12 submitted a non-content empty-result
search, library refreshed, Settings restored. Three consent controls remain enabled
and OFF; keepalive READY/on. No future work/resumption scheduled. App-owned release
ledger records the separately unverified personal PostHog query/persistence path.
