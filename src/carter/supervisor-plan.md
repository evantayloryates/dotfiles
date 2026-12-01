# Carter bundles: resumed plan and smoke evidence

Current follow-up: [InFrame trusted-stub backend v0](backend/README.md) now runs
source-pinned production versions and isolated development on Carter. The
[implementation ledger](backend/WORK.md) records the real first deployment,
A→B→C handoff, recovery tests and exact GitHub/Railway revisions. The experiments
below remain historical; native Plex migration and real image processing are
not included.

2026-12-01. Planning and isolated experiments only. Temporary synthetic launchd
jobs were tested and removed. No production supervisor, application migration,
release hook, tailnet policy or Railway setting was installed.

## Recommended system properties

- yates.live owns application code, declarations, compatibility rules and migrations.
- dotfiles installs the generic controller, launchd integration and machine policy.
- One Carter monolith runs for each required bundle version.
- Native Plex remains one independent installation and database.
- Consumers request immutable bundle identities, never an ambiguous latest version.
- Component fingerprints exclude unrelated app changes from Carter builds.
- Approved releases and artifacts remain independently verifiable.
- New candidates prepare while existing versions continue serving.
- Release generations prevent stale candidates from activating late.
- Failed preparation preserves the current working version.
- Reservations expire; active streams and jobs independently prevent retirement.
- Cached approved bundles recover without GitHub availability.
- Development starts explicitly with isolated state and automatic expiry.
- Stopping a version never deletes its artifacts or application data.
- Backend compatibility does not guarantee uninterrupted Railway video connections.

## What changed after inspecting the actual system

Read-only yates.live trunk audit: `362f13d6b3ef4cf34885bfae12209e020f34a216`,
fetched without changing any checkout. The canonical checkout is another client's
`ety/inframe-ios-foundation` branch with existing Kate edits; it is not current
master and has no Media directory. Its files and the Media worktree were not edited.
Use app files at the approved source revision, not whichever worktree happens to
be open. Current trunk already has app-owned `gateway.mjs` descriptors and
shared runtime validation; extend that declarative approach rather than creating
a second app registry.

Carter resource readback: arm64, eight CPUs, **8 GiB RAM**, about **158.7 GiB free**,
Python **3.9.6**, low observed load. This supports serial candidate preparation,
not a promise that multiple future photo workers and a build fit simultaneously.
Actual production RSS/build measurements must set admission budgets.

Carter's default Homebrew Node is **v26.13.1**, while the audited Railway image
pins Node22 Alpine. Git2.54.0 and Command Line Tools are present. Pin each bundle's
tested runtime/toolchain rather than inheriting the mutable system Node or
assuming Linux-built native modules run on macOS.

Current app-specific Tailscale code starts the private proxy in gateway runtime
startup. Its identity currently reaches Carter's Plex port only. A future
controller endpoint needs an explicitly scoped new route and application
authentication; it cannot reuse that permission as authority for deployment.
No policy or port was changed during this work.

## Release and version handshake

1. A trusted release record identifies the repository SHA, exact required check,
   component dependency closure, toolchain/architecture and artifact digest.
   Only approved trunk releases are executable. Branch names and webhooks are
   hints, never authority. CI and catalog publication must not depend on Carter
   already running the candidate, which would create a deployment deadlock.
2. Carter polls eligible records; a signed or authenticated notification may
   accelerate polling. The record has a monotonic generation, so a slow older
   build cannot override a newer desired release. A rollback is a new authorized
   generation selecting a retained old digest, not a stale replay.
3. Prepare one candidate at a time. Validate content, toolchain, schema contract,
   required storage, singleton ownership and available capacity before activation.
   Artifact closure includes shared packages and lockfile inputs actually used.
   Repeated signals for the same digest coalesce.
4. Persist an activation journal, verify readiness reports the exact bundle and
   dependency identities, and publish the ready capability atomically. Keep the
   previous version and approved artifact until rollback is no longer required.
5. Each Railway instance declares its required Carter bundle in its source-owned
   deployment lock. After its private transport is available, it reserves that
   exact bundle, verifies readiness and renews the reservation. It never silently
   substitutes another version. An authenticated capability does not replace
   normal Media/Plex user authorization.
6. Readiness is specific to an app capability. An unavailable Carter capability
   stays unavailable; unrelated gateway apps continue serving. A compatible old
   capability can bridge a rollout only if the declaration explicitly permits it.
7. Route through one stable private ingress to the pinned monolith. Loopback-only
   per-version listeners are never directly exposed to clients or broad tailnet
   access. Mobile clients use stable APIs, not indefinite bundle reservations.
8. Retire after reservations expire, requests/jobs drain and a grace period passes.
   An unready returning consumer must reserve and reestablish readiness before use.
   Retained artifacts and application state have a separate retention policy.

Provisional defaults, to validate in the first implementation:

| Setting | Initial recommendation | Reason |
| --- | --- | --- |
| Reservation | 120-second TTL; renew every 30 seconds | Tolerates short interruptions without indefinite retention. |
| Control polling | 60 seconds, with jitter/backoff | Recovers lost signals without constant GitHub traffic. |
| Candidate preparation | One build at a time | Carter has 8 GiB RAM. |
| Version admission | Budget for current, previous and candidate; refuse if insufficient | Count limits alone cannot enforce memory safety. |
| Idle retirement | Five minutes after last lease/work, plus no active requests/jobs | Reduces churn while preventing leaked processes. |
| Long drain | Warn after 30 minutes; do not automatically kill active streams in v1 | An idle timer is not permission to interrupt work. |
| Dev | Explicit start, two-hour maximum reservation, isolated instance namespace | Prevents development from becoming another permanent deployment. |
| Artifact retention | Keep current and previous approved bundles; automatic deletion disabled initially | Rollback and deletion policy need separate evidence. |
| Readiness | Exact identity, bounded dependency probes and continuous watchdog | A listening port is insufficient. |

Changing these defaults does not require a new role or a new platform app.
Continuously active old versions can block capacity for a new release; report
that condition and postpone activation rather than killing users' work.

## Railway boundaries requiring explicit treatment

Railway's [pre-deploy command](https://docs.railway.com/deployments/pre-deploy-command)
runs in a separate container, without application volumes or persisted filesystem
changes. It cannot assume the runtime's localhost Tailscale proxy exists.
Use asynchronous Carter preparation plus the runtime capability handshake first.
A later blocking pre-deploy step would need its own bounded authenticated
transport, timeout and retry policy; do not hide a long Mac build in that hook.

[Wait for CI](https://docs.railway.com/deployments/github-autodeploys) can defer
autodeploy until workflow suites finish, but it is not the release authority:
workflow cancellation/skip semantics differ from checking one exact required
gate. Verify the live setting separately before relying on it. No Railway
settings were inspected or changed in this planning pass.

Repository configuration specifies 20-second overlap and drain. Railway's
[deployment teardown](https://docs.railway.com/deployments/deployment-teardown)
eventually stops the previous gateway; keeping Carter v1 alive cannot preserve a
connection through a stopped gateway. Test client reconnect/range resume across
a gateway rollout before claiming uninterrupted streaming. Extending drain time
or changing the video path is a separate measured decision.

Railway [healthchecks](https://docs.railway.com/deployments/healthchecks) gate
activation but do not continuously monitor the live service. Carter needs its
own watchdog, and a separate external check must detect complete home outages.
Shared gateway health must not acquire a new unconditional dependency on Carter.

## Process, storage and security boundaries

Use a small launchd-managed controller plus independently launchd-managed version
jobs, not an unjournaled parent process owning all servers. On controller restart,
reconcile only its own labels and verify process/artifact identity before adopting
or restarting them. Keep job groups independent: the installed launchd manual
states that a dying job's process group is normally killed. Avoid using one shared
process group to preserve versions across controller restarts. Temporary synthetic
launchd bootstrap and controller SIGKILL adoption now pass the experiment below;
persistent login installation and real boot recovery remain untested.

Separate immutable code artifacts from deployment instances. Instance identity
includes environment, bundle and configuration digest; dev and prod cannot share
writable directories, databases, queues or credentials even with identical code.
The experiment packages environment in its fixture manifest; reusing one physical
code artifact across isolated instances remains a production implementation test.

Builds and arbitrary app hooks must not have implicit controller credentials.
Filtering environment variables does not isolate files accessible to the same
macOS user. Before using real credentials, prove a dedicated build identity or
another enforceable sandbox boundary. Use the existing 1Password broker for
authorized provisioning. Unattended credential access after cold boot still needs
a concrete supported design and test; an unlocked desktop or interactive broker
session is not an availability guarantee. No credentials were accessed here.

Use an authenticated control identity scoped to prepare/reserve/status for approved
bundle records. Reject arbitrary shell commands, source URLs, revisions and file
paths. Tailscale reachability alone grants no application permission. Artifact
hashes detect corruption, not who approved a release; real catalog authorization,
signature/check provenance and archive traversal defenses remain first-slice gates.

Native Plex and its database stay outside version replacement. Migrate Media policy
from dotfiles only after the app-owned declaration is available and parity-tested;
never maintain two policy writers. Do not expose Plex state to the first fixture.

For shared application data, require schema compatibility with every live reader
and writer. Use expand/contract migrations; postpone destructive contraction until
old consumers retire. A singleton writer or durable job owner needs fencing checked
at commit. Job completion must be idempotent. Fencing a local job record alone
cannot prevent duplicate external effects; use provider idempotency or an outbox
and reconciliation. Backups and restore drills precede any real migration.

## Smoke evidence

Reproducible [experimental rig](experiments/bundle_smoke.py), Python stdlib only.
Real child HTTP services, real loopback routing, real streaming bytes and SQLite
transactions; expiry uses a deterministic test clock. Not a production controller.

| Scenario | Result on laptop and Carter |
| --- | --- |
| Duplicate prepare preserves process identity | Passed |
| Concurrent duplicate signals start one owned version process | Passed |
| Overlapping consumers retain exact v1/v2 routing | Passed |
| Superseded slow activation cannot replace newer desired generation | Passed |
| Corrupt, unchecked, incompatible or ineligible candidate preserves old service | Passed |
| Wrong health identity or hung health probe cannot activate | Passed |
| Interrupted SQLite activation rolls back | Passed |
| Lease expiry protects an existing stream, then permits idle retirement | Passed |
| Child crash restarts the exact cached bundle | Passed |
| Missing pinned version fails without silent upgrade | Passed |
| Controller reconstruction restores cached active/leased versions and permits rollback | Passed |
| Missing-volume/capacity refusal preserves old service | Passed, injected admission decisions |
| Dev data paths, cross-environment denial and expiry | Passed |
| Backward clock step blocks retirement | Passed |
| Stale or duplicate fenced job completion is rejected | Passed, synthetic local job |

**15/15 locally in 2.879 seconds; 15/15 on Carter in 8.143 seconds.** Remote run
used a task-owned temporary script and loopback ports, then removed only its own
scratch files and terminated its own fixture processes. Resource warnings were
treated as errors. No media folders, tokens or production data were read.

Test source is committed as `e2beb8f7`; SHA256
`956961732003052d99c8bad0298f48d41043cc9b5b3fbe4e90be38988eb38c7c`.
Run `python3 src/carter/experiments/bundle_smoke.py` from dotfiles. Runtime output
stays in the terminal; all generated artifacts live in task-owned temp directories.

Afterward Carter's native Plex launchd job remained running at PID630/run1 and
caffeinate at PID618/run1, both never exited. No production service was restarted.
No GitHub Actions run, Railway deployment or configuration change was triggered.
The obsolete readiness reminder was removed after Taylor resumed the work.

These tests do **not** establish real release authentication, actual memory
enforcement, hard power-loss durability, schema rollback,
production routing, two real video clients, long-stream recovery or an installed
supervisor. The reconstruction test stops owned fixture processes and opens a new
controller object; it is not an actual machine reboot or a supervisor SIGKILL.
The separate launchd experiment below provides actual process-crash evidence.

## Synthetic launchd deployment and crash recovery

Taylor authorized this slice explicitly, with production Plex untouched. The
[launchd rig](experiments/launchd_smoke.py) creates a unique
`com.taylor.carter-synthetic.<random-run-id>` namespace. Every launchctl mutation
is constrained to its fixed fixture names within that namespace. It bootstraps
private temporary plists into the current GUI domain; it never writes to
`~/Library/LaunchAgents` or changes Plex, caffeinate, Tailscale or the login setup.

The controller and each fixture version are independent launchd jobs and process
groups. A process lock excludes a competing controller. Workers report exact
bundle/instance/PID identity and their own active request count, so a replacement
controller does not depend on a lost in-memory stream counter. SQLite stores
active generation and consumer reservations. Candidate activation is transactional.
Fixture bytes, storage and journals remain synthetic and loopback-only.

The same final source passed **13/13 checks on the laptop** (Python3.15.2,
33.824seconds) and **13/13 on Carter** (Python3.9.6,14.710seconds):

| Check | Observed result |
| --- | --- |
| Independent jobs/process groups | Worker groups differ from the controller group. |
| Repeated reconciliation | No duplicate bootstrap or worker PID change. |
| Concurrent controller | Second process exits78 without taking ownership. |
| Overlapping versions | Both exact bundle identities remain available. |
| Controller SIGKILL during a stream | Launchd restarts controller; it adopts both unchanged workers; the original TCP stream completes. |
| Expired lease during that crash | Expiry remains unchanged; worker stays until its request drains, then retires. |
| Retired version artifact | Cached artifact remains after job unload. |
| Worker SIGKILL | Launchd replaces only that version and preserves its bundle identity. |
| Hung synthetic health | Bounded watchdog restarts the unhealthy fixture; the controller remains running. |
| Port collision/impostor200 | Candidate cannot activate; working version remains selected. |
| Controller SIGKILL inside activation transaction | Uncommitted generation disappears; committed v2 stays selected. |
| Explicit rollback | New generation selects the cached, ready v1. |
| Dev storage/expiry and full fixture restore | Separate data paths; expired dev unloads; cached active/leased versions restore without a network fetch. |

The evidence artifact groups retirement/artifact checks together and dev/restore
separately, for13 assertions of lifecycle behavior; see its exact named check list.
On Carter the first controller changed PID20510→20577 while version workers20513
and20553 survived and the stream completed. Worker crash recovery changed
20553→20614; health-watchdog recovery changed20614→20648. PID values are historical
evidence, not identities to signal in future commands.

[Structured evidence](experiments/launchd-evidence.json) records both runs and
source SHA256 `6ab4f0074dce551eb8420cc9f2dbb0e79bfd8a5420ad796018515d6ed4ec9692`.
Both runs verified that every synthetic label and observed fixture process was
absent after cleanup. All task-owned fixture files were removed. A240-second
run deadline bounds fixture activity on an interrupted test; normal-exit retry
policy prevents expired workers from restarting forever. Normal cleanup also
unregisters all jobs, rather than relying on the deadline.

Carter production readback before and after was identical: Plex's launchd job
PID630/run1, caffeinate PID618/run1, both running and never exited. No production
service was signalled/reloaded, no media or credentials were read, and no Railway
deployment or tailnet change occurred. The laptop has no Carter Plex job; its
existing caffeinate job also remained unchanged.

Run explicitly with `python3 src/carter/experiments/launchd_smoke.py` on a Mac
with the user's GUI launchd domain available, without sudo. This creates temporary
jobs and deliberately kills only its own synthetic controller/workers. It emits
one JSON result and cleans up. It is not part of ordinary setup or test discovery.

Limits: this is not a machine reboot, logout/login installation, power loss,
production stream or production controller. A held synthetic TCP response is
not a long Plex playback. Expiry is forced by the test's lease update; production
TTL/clock behavior still needs testing. Short health thresholds and SIGKILL are
fault-injection settings, not an approved production watchdog policy. The next
experiment below covers synthetic approval and transport authentication. Production
release provenance, sandboxing, secret delivery, real capacity limits, durable
external job effects and cross-version data migration remain open.

## Approved-release validation and authenticated synthetic transport

Taylor authorized this follow-up with production Plex untouched. The new
[reproducible rig](experiments/release_transport_smoke.py) passed **21/21 locally**
(Python3.15.2/OpenSSL4.1.0,22.501seconds) and **21/21 on Carter**
(Python3.9.6/LibreSSL2.8.3,10.988seconds). OpenSSL4.1.0 CLI generated the test
certificates and signatures on both machines. [Structured evidence](experiments/release-transport-evidence.json)
binds both runs to source SHA256
`95c2c77c4011a565e1d1d9a55f9228aeeb11b680a09a4440d916b0989de2d7c2`.

The transport is another independent temporary launchd job in the existing
per-run synthetic namespace. It listens on **127.0.0.1 only** and requires mutually
authenticated TLS1.2+ with certificate-chain/hostname checks. No OS trust store,
tailnet policy, production port or Railway setting was changed. Test CA, client,
server and approval-signing keys were generated inside a private task directory;
none were printed or checked into Git. No real deployment credential was enrolled.

Machine certificates identify a scoped deployer or consumer; these are not new
human Media roles. Authorization is checked on every request. Consumers are bound
to an environment and exact bundle digest in their source-lock fixture. They can
reserve and read their own version, but cannot prepare or activate code. A lease
ID is not sufficient without the matching authenticated principal.

Release approval is a separate RSA/SHA256 signature verified with a pinned test
public key. It binds repository, master ref, source revision, workflow, required
check, run/attempt, environment, generation, platform and exact archive/file
digests. A caller-supplied CI success claim is insufficient: the verifier also
requires matching server-owned exact-revision check evidence. The fixture source
is fixed trusted code; approved archives contain only inert data, not arbitrary
executables. This does not establish provenance of real built application code.

Observed checks include:

- Missing, untrusted and expired client certificates fail TLS authentication.
- Clients reject a wrong server CA or hostname; verification was not relaxed.
- Unknown approval signers, signature tampering and wrong release scopes are denied.
- Failed CI and a newer CI attempt override a caller's success claim.
- Corrupt archives, traversal, absolute paths, links and special files are rejected.
- Duplicate JSON fields, oversized bodies and arbitrary command routes are denied.
- Rejected admissions leave the controller/version workers unstarted and cache absent.
- A valid approval starts a real launchd fixture with its exact approved digest.
- A durable generation counter rejects stale approvals, including after transport restart.
- A damaged cached file blocks admission without restarting the healthy version.
- Exact retries return the same result; changed request-ID reuse and expired requests fail.
- Current role, environment, version-lock and lease ownership checks remain enforced.
- Certificate revocation takes effect on the same already-open TLS socket.
- A replacement certificate preserves the stable principal without reviving the revoked certificate.
- Removing a current bundle grant denies an existing lease and previously cached success.
- SIGKILL after reservation commit recovers retry without extending expiry or restarting its worker.
- Two authenticated source-pinned consumers continue using distinct live versions.
- A newly signed rollback generation selects cached v1 while the v2 consumer keeps v2.
- Expired reservations deny new requests without affecting another valid consumer.
- Generated credential files are mode0600; cleanup removes all test credentials and jobs.

The exact21 grouped checks are enumerated in the evidence JSON. Request IDs and
scope-bound results are journaled in SQLite. A retry after a lost response uses
the original reservation identity/time rather than granting another full TTL.
Cached responses must still pass current authorization; this prevents idempotency
handling from bypassing revocation.

Both final-source runs verified every synthetic job label and observed process
absent after cleanup, including the TLS transport. Their temporary data and keys
were removed. Carter's production snapshots matched exactly: Plex job PID630/run1
and caffeinate PID618/run1, both running/never exited. No Plex settings, media,
library data or credentials were read or changed. No CI run or deployment was started.

### Real GitHub source probe, distinct from synthetic approval

A separate read-only GitHub API probe verified the actual private repository and
workflow identity, then matched the master SHA, workflow ID, push event, latest
run attempt and its `required` job. Snapshot at2026-12-01T20:25:17Z:

- Repository ID1476094474; workflow434162115 at `.github/workflows/ci.yml`.
- Exact master `362f13d6b3ef4cf34885bfae12209e020f34a216`.
- Run46726083509, attempt1: completed/success.
- Required job142924741774: completed/success with that same head SHA.

[GitHub evidence](experiments/github-check-evidence.json) records the snapshot.
This read did not issue approval, execute an artifact or trigger a workflow.
**At this earlier checkpoint, the authenticated rig still used injected check
fixtures; the live probe was not wired into approval.** The connected live-provider
experiment below supersedes that gap for synthetic admissions, not production builds.

GitHub's [check-run API](https://docs.github.com/en/rest/checks/runs) distinguishes
head SHA, check identity, completion and conclusion; a name alone is insufficient.
For the real collector, use repository/workflow identity and exact run-attempt
jobs rather than accepting an arbitrary app's similarly named check. GitHub's
[attestation documentation](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations)
limits private-repository attestations to Enterprise Cloud. Since yates.live is
private, confirm feature availability before choosing that issuer; no paid plan
or attestation availability was assumed. A pinned approval-signing identity is
the proven synthetic alternative, not a production key already provisioned.

### Boundary after the original approval experiment

At that checkpoint, TLS and signature checks were real, while the CI provider,
approval authority, deployment locks and payload remained synthetic. The live CI
integration below now replaces the fixture provider when explicitly selected.
No source-owned yates.live declaration, real build attestation, private-network
transport, persistent credential delivery, sandbox or production controller is
installed. Mode0600 does not isolate processes running as the same user. Actual
runtime selection must use a maintained pinned TLS stack, not inherit the test's
system Python3.9. Persistent login/boot, resource enforcement, external-effect
idempotency and real migrations remain untested.

Next at that checkpoint: co-locate the app-owned declaration/release lock,
connect an exact-check collector and deliberately provisioned approval authority,
then integrate one source-pinned consumer against the synthetic controller. Test
offline cached operation, credential rotation and rollback across that real
interface before any Media/Plex migration. Private network exposure needs its
own narrow route and endpoint authentication; the current Plex-only tailnet grant
is not deployment authority. Production Plex remains the unchanged baseline.

To reproduce on the current Macs, explicitly run
`python3 src/carter/experiments/release_transport_smoke.py` with Homebrew OpenSSL4
available. It bootstraps temporary jobs, generates test keys, performs its own
fault injection, emits JSON and cleans up. It is not run by normal setup.
See [Python TLS verification](https://docs.python.org/3/library/ssl.html) and
[tar archive handling](https://docs.python.org/3/library/tarfile.html); the rig
uses explicit member validation and never `extractall`.

## Real GitHub CI connected to synthetic approval

2026-12-01. Taylor authorized wiring the live source into admission, while keeping
production Plex untouched. [The collector](experiments/github_ci.py) is now called
inside signed `prepare` verification in explicit `github-bridge` mode. There is
no fallback to `verified-checks.json`, supplied CI claims or a stale probe file.
Archive/signature validation still precedes admission; only fixed synthetic
worker code executes. The prior `fixture` mode remains explicit for isolated
regression tests and is not evidence of live GitHub validation.

Carter has no GitHub CLI. This experiment leaves the existing CLI authentication
on the laptop. Carter's transport asks a private mode0600 Unix socket inside its
mode0700 run directory for a live check. The synthetic orchestrator forwards that
bounded query/reply over the existing authenticated SSH stdin/stdout channel;
the laptop collector reads `api.github.com` using `gh api --method GET`. No GitHub
token, auth configuration or account session is exported to Carter. No new SSH
forward, tailnet permission, public listener or package installation is needed.
This is an ephemeral operator-bound bridge, not an unattended production service.

The collector fixes the repository ID1476094474, workflow ID434162115, workflow
path and master ref. It validates an exact requested SHA/run/attempt, then:

- Requires a successful completed master push in the same repository.
- Rejects a newer failed run or attempt rather than selecting an older success.
- Reads all bounded job pages and requires exactly one successful `required` job.
- Matches that job's run ID and head SHA; skipped jobs are not success.
- Checks historical revisions remain ancestors of the current immutable master head.
- Reads the run and latest run list again to detect changes during validation.
- Fails closed on unavailable, malformed, ambiguous or incomplete provider data.

Replies are correlated to their query and must contain freshly verified evidence
(at most10seconds old). The server compares that evidence to the signed approval
and records the approval-record hash, archive digest and accepted GitHub facts.
This is a real data dependency during preparation, not a separate diagnostic.
External GitHub state can change after verification; it is a bounded point-in-time
admission check, not a promise to freeze or continuously supervise GitHub runs.

A discovered retry issue was corrected: transient503 results remain pending in
the request journal instead of becoming permanently cached failures. Retrying
the same request after CI recovers revalidates against GitHub and preserves its
original identity/time. Exact successful acknowledgments stay idempotent and do
not repeat admission. Current machine authorization still gates every request.
Existing accepted services and consumer reads do not depend on GitHub availability.

### Current smoke evidence

[Consolidated evidence](experiments/github-ci-live-evidence.json) binds final
source hashes and results for both Macs:

| Test layer | Laptop | Carter | Scope |
| --- | --- | --- | --- |
| Provider-contract tests | 30/30 | 30/30 | Isolated adversarial metadata and IPC cases; no network. |
| Live admission integration | 8/8 | 8/8 | Real GitHub reads inside mTLS signed-prepare path. |
| Authorization regression | 21/21 | 21/21 | Existing explicit-fixture crypto, scope, retry and cleanup checks. |

Live acceptance used exact revision `e30cef2770ce3f555a0998564cad092152615c6a`,
workflow run46739806918, attempt1, required job142973599975. Both runs selected
the then-current master explicitly. Each made five bridge queries, with three
successful fresh checks and two genuine mismatched-run/attempt denials. A fake
passing local file could not start the controller or worker. A valid live-backed
approval then prepared/activated the fixed fixture and served its pinned consumer.

Removing the bridge made a fresh preparation return503 while its old worker/PID
and authenticated read remained healthy. Restoring it allowed the same request
to succeed; an exact duplicate did not make another GitHub request. SIGKILL of
the temporary transport caused the next fresh admission to read GitHub again
and adopt the unchanged worker. No real workflow was rerun to manufacture failures.

An additional live read verified historical revision
`362f13d6b3ef4cf34885bfae12209e020f34a216`, run46726083509/attempt1, required
job142924741774, remained an ancestor of mastere30cef2. This exercises the actual
compare API, separately from synthetic graph tests. The smoke runner may select
an explicitly recorded older passing trunk revision when head is pending; the
admission verifier never substitutes a different SHA/run/attempt for its request.

Final integration timings:17.503seconds locally,16.651seconds on Carter, plus
read-only target selection. The authorization regressions took15.315/11.117seconds.
Each integration made41 read-only GitHub API calls, including selection; the
historical probe made9. These are API reads, not billed Actions runner minutes.
There were no dispatches, reruns, commits or deployments in yates.live.

Every synthetic launchd label, worker, TLS transport, bridge thread/socket and
test credential directory was gone after cleanup. The SSH source staging folder
was also removed before the remote result returned. Production snapshots matched
before/after: Plex job PID630/run1 and caffeinate PID618/run1, running/never exited.
No Plex configuration, catalog, media, account or network policy was changed.

### Reproduction and remaining work

- `python3 src/carter/experiments/test_github_ci.py`: contract tests only.
- `python3 src/carter/experiments/github_ci_integration.py --mode local`: live local experiment.
- `python3 src/carter/experiments/github_ci_integration.py --mode carter`: live SSH-backed Carter experiment.

Both live modes need the laptop's existing read access to the private repository;
they use real GitHub reads and temporary local/remote launchd jobs. No fixture
success is substituted when credentials, GitHub or the bridge are unavailable.
The production signing authority, app-owned declaration, compiled-artifact
provenance and unattended CI identity are still unprovisioned. A successful CI
run plus a signed inert test archive is not proof that a real binary was built
from that revision. Same-user isolation, private-network ingress, machine boot,
capacity limits, schema migrations and offline authorization of a new rollback
remain separate gates. Existing cached operation through an outage is verified;
new admissions deliberately require live validation.

Next: co-locate the release declaration/lock and producer with yates.live, define
the real build-provenance and approval authority, and replace the operator-bound
bridge with deliberately provisioned unattended read-only collection. Exercise
that interface against synthetic workers before changing Media/Plex.

## First implementation slice

1. Freeze a minimal app-owned bundle/deployment schema and fixtures in yates.live;
   add a shared contract package only when its controller/client consumers exist.
2. Implement generic journal/reconciliation and per-version launchd jobs in dotfiles.
   Keep installation explicitly opted in and synthetic by default.
3. Synthetic launchd controller SIGKILL adoption, cached fixture recovery, hang
   handling and port-conflict rejection are now verified. Persistent login and
   actual boot tests remain separate; never reuse Plex's job label.
4. Synthetic signed approvals, exact-check policy, mTLS, archive/path rejection,
   current authorization and crash-safe reservations now pass21 checks on both
   machines. Real CI collection is now connected and tested through the synthetic
   admission path; real issuance/build provenance, isolation and offline boot
   remain separate gates.
5. Integrate one source-pinned Railway consumer against the synthetic Carter monolith.
   Verify overlap, lease renewal, feature-local failure and rollout interruption.
6. Only then migrate the stateless Media adapter/policy with a reversible switch;
   keep native Plex startup/database and the current working playback path intact.
   Add Pics after its storage/job contracts and backup plan are explicit.

Next confidence work is the app-owned release/build-provenance contract and an
unattended issuer/collector against the synthetic controller, followed by persistent
login recovery testing. Keep live Media cutover separate. No production supervisor
is installed and these experiments do not authorize a production migration.


## Carter-local unattended CI collection — completed synthetic slice, 2026-12-01

The [collector runbook](ci/README.md) and [live recovery evidence](ci/unattended-live-evidence.json)
now replace the laptop dependency for synthetic admission. A private, selected-repo
GitHub App grants only Actions/Contents/Metadata read. Its actual key is in System
Keychain, signing-only and non-exportable. Native signing succeeds as `taylor`
without UI; a different signed caller is denied. Tokens remain in RAM and renew
through the App installation API, with repository and permission readback.
1Password holds escrow only; neither it nor `gh` is required at runtime.

The one-shot Carter LaunchAgent ran after its SSH launcher disconnected and
passed9 live checks: forged-CI and wrong-attempt denial; signed admission and
activation; pinned consumer reads; collector outage denial with the accepted
worker retained; restored/idempotent retry; transport restart; collector SIGKILL,
fresh token mint and renewed CI validation. The exact yates.live source was
`e30cef2770ce3f555a0998564cad092152615c6a`, workflow run46739806918 attempt1,
required job142973599975. No GitHub Actions job was started or rerun.

[Installer checks](ci/installation-live-evidence.json) repair inert generated-runtime
drift, replace only the collector, prove live CI afterward and preserve its PID
and helper hash across two subsequent no-op installs. The teardown race discovered
in the first update is handled with bounded launchd state waits/retry. Native
import self-tests pass on both Macs, alongside13 credential and34 provider/socket
unit checks; prior signed-transport21 and local live-bridge8 regressions passed.

Plex remains PID630/run1 and caffeinate PID618/run1. No media, native Plex setting,
Railway runtime or tailnet grant was touched. The persistent collector and machine
key are intentionally retained; all temporary enrollment/smoke jobs, synthetic
keys/workers and auditor artifacts are removed after readback. Cold boot/logout
is not tested because it would disturb Plex. Real artifact provenance, unattended
release issuance, and production application-bundle rollout are separate next work.
