# Carter bundles: resumed plan and smoke evidence

2026-12-01. Planning and isolated experiments only. No live supervisor, application
migration, release hook, tailnet policy or Railway setting was installed.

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
process group to preserve versions across controller restarts. Actual launchd
installation, controller SIGKILL adoption and boot recovery are still untested.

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
enforcement, launchd ownership/adoption, hard power-loss durability, schema rollback,
production routing, two real video clients, long-stream recovery or an installed
supervisor. The reconstruction test stops owned fixture processes and opens a new
controller object; it is not an actual machine reboot or a supervisor SIGKILL.

## First implementation slice

1. Freeze a minimal app-owned bundle/deployment schema and fixtures in yates.live;
   add a shared contract package only when its controller/client consumers exist.
2. Implement generic journal/reconciliation and per-version launchd jobs in dotfiles.
   Keep installation explicitly opted in and synthetic by default.
3. Prove real controller SIGKILL adoption, startup recovery, hang handling and port
   conflict rejection in a dedicated test namespace. Never reuse Plex's job label.
4. Add approved-release verification and narrow authenticated transport. Exercise
   archive/path rejection, credential isolation, offline boot and forged reservations.
5. Integrate one source-pinned Railway consumer against the synthetic Carter monolith.
   Verify overlap, lease renewal, feature-local failure and rollout interruption.
6. Only then migrate the stateless Media adapter/policy with a reversible switch;
   keep native Plex startup/database and the current working playback path intact.
   Add Pics after its storage/job contracts and backup plan are explicit.

Next confidence work is an installed **synthetic launchd fixture**, not a live Media
cutover. This planning result does not claim a supervisor is installed or authorize
an unreviewed production migration.
