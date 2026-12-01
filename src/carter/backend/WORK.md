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

Current persistent CI collector is live; no production supervisor or Inframe
Carter app is installed yet. No approval requested yet for a new network route.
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
- Task-owned browser tabs: t27 failed GitHub OAuth (cancelled, no org grants),
  t28 personal Google/Tailscale policy page. Close only those when finished.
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
