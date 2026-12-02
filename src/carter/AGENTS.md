# Carter application-service requests

Read `backend/README.md` for installed host capabilities and the current evidence.
The cross-app product/release workflow lives in yates.live at
[`docs/carter-services.md`](https://github.com/evantayloryates/yates.live/blob/master/docs/carter-services.md).
Read it for requests to add or change an app's Carter slice. Locate an up-to-date
checkout/worktree rather than treating a stale feature branch as current policy.

## Implicit work and ownership

- A request to implement/set up/fix a live Carter capability includes the normal
  scoped dev, bootstrap, provisioning, release and verification work. Infer routine
  choices and continue without asking Taylor to name each step. Respect dev-only,
  planning, review and deployment holds. A documentation-only task changes no
  runtime settings, credentials, infrastructure or running services.
- App code, declarations, consumer locks, authorization, rollout overrides and
  app-specific docs belong beside the owning app in yates.live. Dotfiles owns
  reusable installation, launchd, reconciliation, networking and host operations.
  Do not duplicate app business logic or create app-specific host snowflakes.
- Reuse the installed supervisor and read-only GitHub identity. Install/update
  the host idempotently when needed; provision only the new app's scoped machine
  credential through the shared broker. Keep runtime collection independent of
  the laptop and 1Password. Preserve existing app grants and secret boundaries.
- For first setup, prove that an approved app declaration boots its first worker
  without an existing app-specific job. For changes, inspect current/serving
  versions and leases; preserve immutable production code and isolated hot reload.
- Production supports trusted schema1 stubs and declared schema2 `job-ticket-v1`
  bundles with hashed flat Python/Swift files. The ingress accepts only bounded
  opaque tickets; app-owned code controls the fixed processing/callback contract.
  Read the owning app's current declaration and release evidence. Do not add
  arbitrary build hooks, commands, media mounts or database credentials. The
  separate expiring `dev-api` experiments are not production proof; see
  `backend/DEVELOPMENT-INFERENCE.md`. New capabilities still require contracts,
  tests, exact CI and scoped live verification before activation.

## Favor convenient small-app iteration

Taylor's suite has few users. Prefer a simple reversible rollout and short overlap
over perfect availability or elaborate release ceremony. Use judgment from actual
clients, state and work duration; do not ask Taylor to tune ordinary timers.

The runtime fallback is still24h overlap/300s patch grace, not a mandatory wait.
The yates.live guide suggests explicit300s/30s for routine compatible stateless
changes and0–5s admission grace for a rapid correction when appropriate. These
are agent starting points, not changes to live/global defaults. Reevaluate inherited
emergency overrides and choose longer compatibility for old clients/stateful work.

Keep current plus a useful fallback; use explicit retention for A+C when B is
superseded. Allow separate candidate/drain capacity (normally4 running app
versions). Do not wait for an overlap timer before preparing the next release.
Preserve last-serving protection, valid leases and in-flight work. Resolve capacity
through supported reconciliation; never kill serving work, weaken checks/auth or
delete artifacts to force progress. An app-scoped brief interruption/retry can be
a reasonable tradeoff; material data loss or unrelated downtime is not routine.

## Verification and reporting

Smoke test the changed conditions as you go. Distinguish real gateway/Carter
behavior from fixture/local/CI proof. First deployment, hot reload isolation,
version handoff, authentication denial and recovery each need relevant evidence;
reuse unchanged evidence rather than rerunning every test on every small patch.
Keep GitHub Actions targeted, preserve required exact-revision gates, and avoid
unnecessary gateway builds or iOS/macOS jobs for backend/documentation changes.

Record the selected rollout, known-good fallback, exact revisions, live findings,
limitations and cleanup in the existing app PR/checkpoint and host evidence when
host changes occurred. Ask only for a truly necessary human decision/approval;
continue independent authorized work. Native Plex, private media and unrelated
services stay untouched unless explicitly in scope. Existing deletion, credential,
account-access and publication rules still apply.
