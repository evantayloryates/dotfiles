# Carter-local GitHub CI collector

This is an opt-in, experimental collector for the **synthetic** supervisor
approval path. It does not migrate, restart or reconfigure production Plex.

## Current checkpoint — 2026-12-01

- Private GitHub App **Yates Carter CI Collector**, app6015072,
  installation188013014, is installed only on `evantayloryates/yates.live`.
- Its permissions are exactly Actions read, Contents read and Metadata read.
  It cannot dispatch jobs, write source or change repository settings.
- The RSA key is escrowed through the shared 1Password broker; `app.json`
  contains only public identifiers and the broker reference, never its value.
- Carter independently minted two distinct, repository-restricted installation
  tokens and validated the real current master CI run. See
  [one-shot API evidence](memory-api-evidence.json). That probe received the
  key into RAM once; it is **not proof of persistent unattended credentials**.
- Credential renewal/scope tests pass13/13 on both Macs; exact-CI/private-socket
  tests pass34/34 on both. Local signed/mTLS regression passes21/21; the existing live GitHub
  bridge admission regression passes8/8 (41 read-only API calls, no CI runs).
- Persistent activation remains pending macOS Keychain enrollment. The initial
  direct-SSH authorization failed with `-60007`; a GUI-session authorization
  reached the import but did not store the key. No plaintext-file fallback was
  installed. A temporary generated-key diagnostic is awaiting administrator
  approval. Native key parsing itself passed.

## Runtime boundary

`runtime.py` replaces the laptop `gh` bridge with Carter's own GitHub App
identity. It obtains a short-lived JWT from `keychain-helper`, requests an
installation token restricted to repository ID1476094474 and the three read
permissions, validates the returned scope, and retains the token only in RAM.
Tokens refresh before expiry. Public HTTPS uses macOS `/usr/bin/curl` and its
OS TLS implementation, rather than Carter's older Python LibreSSL build.
Headers and payloads enter curl through stdin; credentials never enter argv,
URLs, files, source control or logs.

The private Unix socket admits only the same macOS uid. It exposes the existing
exact SHA/workflow/run/attempt/required-job validator, not arbitrary GitHub API
requests. The approval transport's `github-local` mode takes its socket from
trusted server configuration and validates private ownership/modes. It never
falls back to fixture evidence, the laptop bridge or stale successful results.
A signed approval and inert archive validation remain separate requirements.
Existing accepted synthetic services continue when GitHub is unavailable.

This boundary trusts Carter's `taylor` account and its installed source/helper;
it does not claim to resist compromise of that same account or an administrator.

## Installation and enrollment

Run as `taylor` **on Carter**, from this source tree:

```sh
python3 src/carter/ci/install.py
```

The host/user guard refuses other Macs. The installer prepares the private
`~/Library/Application Support/carter-ci` runtime and public configuration.
Before enrollment it reports `prepared:true`, `installed:false` and
`enrollment_required:true`; it does not start a nonfunctional service.

`machine_enroll.py` accepts the escrowed PEM only through stdin. An authorized
provisioner must use the absolute shared broker wrapper, capture privately,
and pipe directly over authenticated SSH to that script. Do not paste the key
into a shell command or create a PEM file. The one-time OS approval belongs to
Taylor. A root helper reads a mode0600 temporary Unix socket whose server checks
its peer uid, then imports the key into System Keychain. GUI-session launchd is
required to surface macOS authorization; launching the prompt directly from SSH
is unsupported by Carter's security session.

The intended Keychain ACL trusts only the signed helper. Runtime Security calls
disable UI and private-key export is not implemented. Enrollment must pass the
ordinary-user signing probe before being considered complete. System Keychain
behavior is currently under live verification; do not describe it as established.
An existing enrolled helper is not automatically rebuilt: changing its code
identity requires a separately reviewed Keychain trust migration.

After enrollment rerun the installer. It installs
`~/Library/LaunchAgents/com.taylor.carter-ci-collector.plist` with RunAtLoad,
KeepAlive and restart throttling. No-op setup preserves a healthy process and
helper identity. It creates no network listener or tailnet grant.

```sh
python3 src/carter/ci/runtime.py --config "$HOME/Library/Application Support/carter-ci/config.json" --probe-refresh
python3 src/carter/ci/smoke.py --config "$HOME/Library/Application Support/carter-ci/config.json"
```

The first command prints only renewal/scope booleans. The second uses real
GitHub checks inside signed synthetic admission, verifies outage denial while
an accepted service keeps working, restores the collector, and tests SIGKILL
recovery. It must run without a laptop RPC channel; a passing one-shot token
probe does not replace this test. Temporary synthetic jobs/keys are removed;
the permanent collector is retained.

## Operations and rollback

Inspect `status.json` for PID, token-mint/API-read counts and last-request result.
It contains no tokens. A missing/locked key or provider failure denies new
admission; repair credentials rather than accepting fixture evidence. Logs are
private and must remain sanitized.

To stop this new collector only:

```sh
launchctl bootout gui/501/com.taylor.carter-ci-collector
```

Re-enable with the idempotent installer. GitHub installation suspension/revocation
stops future access independently; keep the escrow and signing key until a
reviewed rotation/removal. Rollback never targets Plex, caffeinate or their
launchd labels. These tests do not establish cold-boot/logout recovery, real
artifact provenance, a production approval issuer or production bundle rollout.

Checkpoint cleanup: the GitHub enrollment listener and its own browser tab were
closed. One-shot auth/key-parse source and binaries were removed from Carter.
The pending generated-key diagnostic retains only its own one-shot launchd job,
public logs and plist (`com.taylor.carter-ci-test.6785d598`); finish/read/clean
these after Taylor approves. No PEM or installation token is retained there.
Carter's Plex PID630/run1 and caffeinate PID618/run1 were independently read
back unchanged. The permanent CI collector is not yet loaded.
