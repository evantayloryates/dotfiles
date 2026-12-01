# Carter-local GitHub CI collector

This is an opt-in, experimental collector for the **synthetic** supervisor
approval path. It does not migrate, restart or reconfigure production Plex.

## Current checkpoint — 2026-12-01

**Installed and live on Carter.** Production Plex and caffeinate remain on
PID630/run1 and PID618/run1 respectively; neither was changed or restarted.

- Private GitHub App **Yates Carter CI Collector**, app6015072,
  installation188013014, is installed only on `evantayloryates/yates.live`.
  Its permissions are exactly Actions read, Contents read and Metadata read.
- The actual App key is in System Keychain, non-exportable and signing-enabled.
  The ordinary-user trusted helper signs without UI. An independently signed
  auditor was denied signing (`-25293`). See [Keychain evidence](keychain-live-evidence.json).
- Carter minted two distinct, correctly scoped installation tokens using that
  native key. Token renewal/scope tests pass13/13 and provider/socket tests34/34
  on both Macs. The earlier [one-shot RAM-key proof](memory-api-evidence.json)
  is historical, separate evidence.
- [Unattended admission/recovery](unattended-live-evidence.json) passes9/9. It
  ran as a one-shot Carter LaunchAgent after the SSH launcher exited, using no
  laptop bridge, personal GitHub token, GitHub CLI or 1Password runtime session.
- Real GitHub checks reject forged local evidence and wrong attempts; signed
  preparation/activation and pinned reads work. Stopping the collector denies
  new admissions while an accepted synthetic worker keeps running. Restoration
  revalidates; exact duplicate requests are idempotent. Transport and collector
  SIGKILL recover without replacing that worker; the collector mints anew.
- [Installation evidence](installation-live-evidence.json) verifies repair of
  inert generated-runtime drift, collector replacement, live CI after update,
  and two no-op installs preserving its PID and helper identity.
- Local signed/mTLS regression passes21/21; the existing laptop-bridge live
  regression passes8/8. No GitHub Actions workflow was dispatched or rerun.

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
its peer uid, then imports the key into System Keychain with signing-only use,
a caller-specific ACL and extraction disabled. GUI-session launchd is
required to surface macOS authorization; launching the prompt directly from SSH
is unsupported by Carter's security session.

The intended Keychain ACL trusts only the signed helper. Runtime Security calls
disable UI and private-key export is not implemented. Enrollment must pass the
ordinary-user signing probe before being considered complete. The persisted
non-exportable flag and rejection of a different signed caller were read back
independently, without printing private material.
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

The file-Keychain path deliberately uses `SecItemImport` and an exact namespaced
label. The earlier `SecKeyCreateWithData` → file-based `SecItemAdd` failed with
`-50`, and ApplicationTag did not survive file-Keychain import. Generated-key
self-tests now cover import, saved-label lookup, signing, non-exportability and
temporary Keychain cleanup on both Macs. These APIs are deprecated but available
on Carter's current macOS; do not silently substitute a different Keychain or
broaden ACLs. [Apple import API](https://developer.apple.com/documentation/security/secitemimport(_:_:_:_:_:_:_:_:))
and [import attributes](https://developer.apple.com/documentation/security/secitemimportexportkeyparameters/keyattributes)
document the file-Keychain path and non-exportable flag.

[Final cleanup](cleanup-live-evidence.json) removed the one-shot enrollment/diagnostic/smoke jobs, synthetic
credentials/workers and temporary auditor files; the permanent collector,
System Keychain app key, public source/config and 1Password escrow are retained
intentionally. The GitHub enrollment listener and its browser tab are closed.
No production media was read or exercised. Cold boot/logout, actual application
artifact provenance and a production supervisor remain untested/unimplemented.
