# Carter supervisor and versioned application bundles

Original planning checkpoint, 2026-11-29. Taylor resumed planning and isolated smoke testing on 2026-12-01. The [resumed plan and evidence](supervisor-plan.md) supersede the deferred status and initial handshake assumptions below. The [InFrame trusted-stub v0 implementation](backend/README.md) now supplies
source-pinned production collection, isolated hot reload and versioned workers.
The broader capabilities below remain a roadmap; Plex migration is excluded.

Resume result: 15 lifecycle experiments passed locally and on Carter using only disposable loopback fixtures. Existing Plex/caffeinate jobs remained running. The next implementation slice is synthetic launchd ownership/recovery, approved-release verification and a source-pinned consumer; live Plex policy migration comes afterward. See the resumed plan for test limitations and proposed defaults. Historical playback statements below describe the original checkpoint; later real off-LAN browser playback and saved resume evidence are in [Media launch](media-launch.md).

Launchd follow-up: Taylor explicitly authorized synthetic deployment and crash testing. Thirteen checks passed locally and on Carter using temporary independent launchd jobs, including controller SIGKILL during an open stream and an uncommitted activation. Existing workers survived controller restart; cleanup verified all synthetic jobs/processes gone. Production Plex/caffeinate PIDs and run counts were unchanged. See [the plan's launchd evidence](supervisor-plan.md#synthetic-launchd-deployment-and-crash-recovery) and [structured results](experiments/launchd-evidence.json). Next is approved app declarations and authenticated synthetic transport; persistent login/real boot and production migration remain untested.

Approval/transport follow-up: 21 checks now pass locally and on Carter for signed release policy, mutual TLS, archive rejection, current authorization, source-pinned versions, rollback and crash-safe retries. All keys/jobs are synthetic and removed; production Plex remains PID630/run1. A separate read-only GitHub probe confirms the actual exact-master required gate, but the test authority still uses server-owned CI fixtures: the live collector is not integrated. See [approval/transport evidence](supervisor-plan.md#approved-release-validation-and-authenticated-synthetic-transport). Next is an app-owned declaration and real provider/client integration against the fixture, not a production cutover.

Live CI follow-up supersedes that disconnected-provider limitation: signed preparation now requires fresh real GitHub validation in explicit github-bridge mode, with no fixture fallback. Both Macs passed30 provider-contract tests,8 live-path checks and21 authorization regressions. Carter uses a temporary authenticated SSH metadata bridge to the laptop's existing GitHub CLI; no GitHub credential was copied. All fixture jobs/keys/bridge sockets were removed and Plex stayed PID630/run1. See [connected CI evidence](supervisor-plan.md#real-github-ci-connected-to-synthetic-approval). Next is app-owned declarations, real artifact provenance and an unattended issuer/collector; production remains untouched.

## Purpose and ownership

Make Carter a persistent deployment target for yates.live, starting with Media/Plex and later Pics/InFrame. One physical machine hosts one application monolith per required version, managed by a stable supervisor.

- **yates.live** (`/Users/taylor/src/github/yates.live`): application source, Carter components, configuration, deployment declarations, checks, and operating instructions live beside their owning apps. Shared contracts belong in platform packages only when genuinely shared.
- **dotfiles**: idempotent machine bootstrap, networking, launchd integration, generic supervision, and deployment reconciliation. Move existing Plex-specific policy into Media during the migration; retain one source of truth.
- This brief stays beside Carter setup until implementation establishes the permanent cross-repo documentation links.

## Proposed deployment behavior

1. App declarations specify dependencies, supported contracts, startup/readiness, storage, secret references, resource limits, and singleton requirements.
2. Releases identify immutable source and artifacts. Component fingerprints avoid rebuilding Carter for unrelated repository changes.
3. Carter retrieves only eligible releases that passed required checks. Deployment signals accelerate preparation; periodic reconciliation recovers missed signals.
4. Build and validate the candidate separately while existing versions serve. Serialize activation and persist enough state to recover interrupted updates.
5. Railway deployment preparation requests the required Carter capability. Dependent features cannot activate prematurely; unrelated apps remain available.
6. Authenticated consumers explicitly select compatible versions and renew reservations. Active streams and jobs also protect versions from retirement.
7. Stop retired versions only after reservations expire, work drains, and a grace period passes. Returning consumers reestablish readiness before serving dependent traffic.
8. Keep a working version and rollback artifacts. Failed builds or activations preserve the working configuration; reboot restores cached services without GitHub availability.
9. Native Plex remains one persistent installation with its existing database and media. Versioned adapters share it through an explicit contract; Plex upgrades have separate maintenance rules.
10. Shared writable state requires compatible migrations and exclusive ownership where needed. Durable jobs declare compatibility; retries use idempotency or reconciliation.
11. Mobile apps depend on supported APIs rather than reserving a Carter build indefinitely. Server-side connections use scoped authentication over Tailscale; viewers need no VPN.
12. Launchd handles process restarts; application probes handle hangs. GUI-dependent Plex retains its verified automatic-login startup. External monitoring detects complete machine outages.

## Development and operational safeguards

- Use the same declarations with isolated ports, credentials, databases, queues, and writable storage. Start development explicitly with automatic expiry.
- Prefer synthetic fixtures; no default access to production media or credentials. Give production resource priority and delay builds when capacity is insufficient.
- Never execute arbitrary requested revisions or untrusted PR code with production credentials. Keep secrets outside Git/artifacts and support unattended credential retrieval.
- Expose desired/running versions, consumers, readiness, deployment errors, and rollback availability. Limit and redact logs.
- Stopping an idle process does not delete media, databases, or retained releases. Define retention separately.
- Keep GitHub Actions selective; build macOS components on Carter without turning production into a general-purpose CI runner.

## Existing baseline

The current [Carter setup](README.md) already provides SSH/VNC, Tailscale, automatic login followed by desktop lock, caffeinate, and supervised native Plex. The generic versioned deployment system above does not exist yet.

Coordinator smoke tests on 2026-11-29 passed 27 synthetic gateway checks covering routing, grants, provider identity rejection, rescan authorization, and ranges. Carter health, LAN HTTPS, private Tailscale range reads, an 8 MiB transfer, and four concurrent 1 MiB reads passed using a PG film. These establish neither public relay behavior nor real account linking, revocation, native-client integration, or long playback through the proposed endpoint. Adult-labeled material stayed outside testing.

## Decisions to settle when resuming

- Release authority, immutable artifact format, and exact Railway preparation/readiness handshake.
- Reservation expiry, drain limits, rollback retention, supported API versions, and admission limits during partitions.
- Singleton upgrade rules, migration rollback limits, durable job ownership, and backup/restore procedures.
- Public playback relay placement, costs, Plex account linking/reconciliation, and revocation semantics.
- Supervisor privilege boundaries, unattended credentials, and compatibility between dotfiles runtime and app declarations.

## First implementation slice

Review these choices with Taylor, inspect both repos and active work, then implement the smallest generic controller plus a synthetic Media bundle. Prove prepare/activate/drain/rollback and isolated development before migrating live Plex policy or adding Pics workloads. Test duplicate signals, overlapping releases, crashes, reboot, missing drives, network partitions, and duplicate jobs. A single machine still has power/hardware outages; singleton upgrades may require maintenance.

Reference existing yates.live `docs/ci-and-release.md`, `services/gateway`, and `packages/jobs-contract`; the Media worker's `apps/media` holds the separate launcher/provider work. Consult current [Railway deployment hooks](https://docs.railway.com/deployments/pre-deploy-command) and [health checks](https://docs.railway.com/deployments/healthchecks) when implementing the handshake. This checkpoint authorizes no production deployment.


## Implementation checkpoint — 2026-12-01

The [Carter-local collector](ci/README.md) is installed with a non-exportable
System Keychain GitHub App key. It passed9 real-CI synthetic admission/recovery
checks without a laptop bridge, including collector SIGKILL and renewed tokens.
Production Plex remains untouched. Continue with real artifact provenance and
release-authority design before any production bundle migration; cold boot
remains untested. Detailed evidence and cleanup are in the collector runbook.
