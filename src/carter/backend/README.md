# Versioned Carter backends

Dotfiles owns the machine service. App source and declarations belong beside the
app in yates.live; the first working slice is `apps/pics/carter/`. The installed runtime supports schema1 stubs and schema2 `job-ticket-v1` bundles.
InFrame0.3.0 selects the latter for its experimental opt-in photo jobs; its app-owned
processing docs/checkpoint define behavior and live evidence. Separate expiring
HTTP inference experiments are described in [development inference](DEVELOPMENT-INFERENCE.md).
Native Plex, its media paths and its supervisor are separate.

Agent requests follow [Carter's operating instructions](../AGENTS.md) and the
[yates.live service workflow](https://github.com/evantayloryates/yates.live/blob/master/docs/carter-services.md).
Routine releases should favor short, reversible iteration for this small suite;
choose app-owned overrides from the actual compatibility needs. The runtime
fallback values below remain unchanged by that guidance.

## Bootstrap and new apps

On Carter, with its existing read-only GitHub CI collector configured, run:

```sh
~/dotfiles/bin/carter backend install
```

The idempotent installer copies its fixed runtime into
`/Users/taylor/Library/Application Support/carter-backend/source`, preserves
configuration/journal/artifacts, and installs `com.taylor.carter-backend`.
Only a changed controller is restarted; independent app workers are adopted.
A fresh installation initially binds loopback and has no network principals.
The deployed Carter additionally binds its exact tailnet IP at TCP8443. It
exposes no public/LAN port and has no network deployment command.

For another app, add `apps/<app>/carter/release.json` and `responses.py` in
yates.live, following the owning app's supported schema1 or schema2 declaration. The machine creates that app's
first production job after exact master CI passes; no placeholder process or
manual app-specific launchd job is necessary. A new app's consumer still needs
one explicit machine-credential provisioning step and its app-owned client.
Run `python3 src/carter/backend/provision.py --app <app>` from dotfiles only
when authorizing that app: it creates/reuses a broker-escrowed credential,
installs only an app/prod hash, and stages two Railway variables without deploy.
The existing narrow server-side tailnet route is shared. Provisioning cannot
create an application grant or bypass yates.live's identity checks.

## Development and release control

```sh
carter backend status --app pics
carter backend dev --app pics --source /absolute/yates.live/apps/pics/carter --watch
carter backend dev-call --app pics
carter backend dev-stop --app pics
carter backend poll --app pics
```

Development runs explicitly, expires within two hours, uses a separate mutable
module directory and lease/job namespace, and hot reloads in the same process.
Invalid source preserves the last good module. Production artifacts are immutable.
The generic ingress receives no photo bytes, media mounts or app database
credentials. A schema2 app worker may fetch its own encrypted input using a scoped
job capability; that application behavior is not a general host-side file service.
This is same-user separation for trusted code, not an operating-system sandbox.

The collector polls master every30 seconds with Carter's installed nonexportable
GitHub App identity. It requires the exact successful master `required` job,
checks blob identity, compiles the declared module, prepares the worker, verifies
readiness, and rechecks master before activation. No laptop/1Password runtime
session, untrusted PR build hooks or arbitrary revisions are admitted. Cached
workers run independently of the controller and GitHub. Failed preparation,
stale generations, source outages or resource limits preserve existing workers. Restoration also
honors still-valid leases after the old-version admission cutoff.

Version policy defaults: overlap24h, two minor lines, superseded-patch grace5min,
maximum four running app versions including candidates/draining workers. An
explicit `retain_versions` list chooses A+C across three minor lines. Each release
may override the windows. Current + old retained/draining versions share no
mutable stub state. Workers stop only after the new-admission window, leases,
and in-flight work finish. Capacity refusal retries later instead of killing work.

Gateways pin an exact source fingerprint. New gateways reserve as candidates,
renew120s leases every30s, and mark serving only after the public app shell reports
their fingerprint. The last publicly serving version is preserved across a failed
replacement/network partition. A newer serving signal cannot be rolled back by
an older gateway. Graceful shutdown releases its lease; crash cleanup waits for
expiry. Dev expiry remains a hard admission bound. Stopped cached artifacts are
retained; code/data deletion is a separate explicit policy.

## Evidence and limits

Schema2 `job-ticket-v1` adds bounded background-job admission,
hashed flat Python/Swift inventory and immutable development reload/drain. It is
installed on Carter after40 native policy/auth/lifecycle tests. InFrame's
source-owned0.3.0 production declaration passed exact master CI and prepared its
schema2 worker automatically. App-owned processing and release evidence remain
in yates.live; a generic worker ready signal alone is not a completed photo job.
For schema2 dev, `--context-file /absolute/private.json` accepts only
`{"origin":"https://<private-host>.ts.net:<port>","access_token":"<dev-token>"}`
from a0600 file. The token goes over SSH/stdin to a private per-bundle snapshot,
never status/argv. Development callbacks use that fixed origin; production app
source fixes its own control-plane destination. It is not a generic URL/command API.

[Active checkpoint](WORK.md) records live revisions and remaining steps.
`handoff-test-evidence.json` records 9 policy, 11 source/auth and 16 real launchd
checks on Carter. `dev-watch-evidence.json` records actual SSH watch/hot reload
alongside production. `controller-recovery-evidence.json` records live controller
SIGKILL recovery with unchanged application, Plex and caffeinate workers.

The host does not claim hostile-code isolation, cross-machine disaster recovery
or a new cold-boot test. Image processing, durable app queues, writable schema
compatibility and account/consent rules are implemented and verified by each
owning app, not inferred from the generic lifecycle tests. The prior signed/mTLS fixtures remain experiments; this v0 production
path trusts exact approved master source over app-scoped authenticated Tailscale.
Expanding executable capabilities needs its own contract and tests.
