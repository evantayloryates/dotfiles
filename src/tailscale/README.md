# Tailscale setup

`install.sh` runs `install_tailscale.sh` after installing the shared 1Password
broker. Run this stage alone with:

```sh
~/dotfiles/install_tailscale.sh
~/dotfiles/install_tailscale.sh --check
```

On macOS without Tailscale, setup downloads the standalone app from Tailscale's
official stable-channel metadata, verifies its Developer ID signature (team
`W5364U7YZB`) and Gatekeeper acceptance, and installs it in `/Applications`.
Downloads and extraction use task-owned temporary storage, removed on completion.
Existing installations are reused; setup never overwrites an installed app or
installs a second variant. A running Theo-style `tailscaled` daemon is reused
instead of installing a competing app. Linux/devcontainers skip this app stage.

The script sets the standalone app's `TailscaleStartOnLogin` preference
and registers `~/Library/LaunchAgents/com.taylor.tailscale-app.plist` to open the
app in the Aqua login session. This explicit launchd entry is verified separately
from the preference. An already loaded entry is not restarted, and a custom file
at that path is preserved with an actionable error. It then opens the app.
The first **Network Extension / VPN approvals belong to the
person at the Mac**. Setup stops with an actionable message until onboarding is
ready; it never changes SIP, TCC databases, or approves authentication prompts.
`--install-only` installs/opens the app without reading any credential.
When the extension inventory says `activated waiting for user`, the error names
**General > Login Items & Extensions > Network Extensions**. A configured entry
on the separate VPN settings page does not establish extension approval.

When the client needs login, the script uses **only**
`~/dotfiles/bin/op`, with an explicit account and a vault-scoped `op://` reference
from `config.json`. The current reference is the existing reusable, pre-approved
enrollment key in Taylor's personal account's Theo vault, expiring 2027-01-02.
The key was originally used for Theo; the item notes explicitly allow reuse.
The config file contains the reference, never the secret. A rotated key can be
stored in that item or the non-secret reference can be updated.

The broker command is short and returns its captured credential only to its
immediate consumer. The key travels through an anonymous stdin pipe to
`tailscale up --auth-key=file:/dev/stdin`; it is never put in command arguments,
environment variables, preferences, shell history, logs, or a plaintext file.
Credential-bearing enrollment output is suppressed on failure. A broker refusal
or unavailable broker fails closed: no direct Homebrew `op`, cached key, or
alternative credential service is used.

For a first bootstrap controlled from another enrolled Mac, `--auth-key-stdin`
accepts that Mac's broker result over the already authenticated SSH stream.
Normal future runs use the local shared broker. This transport does not cache
the key on either machine or establish another broker authorization session.

Healthy Running nodes never fetch the enrollment key or reauthenticate. Stopped
nodes reconnect with their existing login. Existing devices on a different
tailnet are left untouched; setup never forces logout, changes account, or uses
`--reset`. The expected MagicDNS suffix is checked before declaring readiness.
Setup enables Tailscale DNS and incoming connections for SSH/Screen Sharing;
it preserves unrelated route/exit-node preferences and does not enable Tailscale
SSH, Funnel, or router port forwarding. Ordinary OpenSSH account keys still
authenticate `carter ssh`.

`--check` reports only the local node's backend, tailnet, DNS name, addresses,
online state, and node-key expiry. It does not export the peer list or auth URL.
Node-key expiry is separate from the enrollment key's expiry; setup does not
silently disable expiry. Start-at-login does not prove access after a cold boot
or before FileVault unlock. Reboot/unattended behavior requires a separate live
qualification; no reboot is performed by this installer.

Tests: `python3 -B -m unittest discover -s src/tailscale -p 'test_*.py' -v`.

## Carter qualification checkpoint — 2026-11-29

Installed official standalone 1.104.7 on Carter, with Tailscale Developer ID and
Gatekeeper checks passing. The initial macOS gate was the separate Network
Extension approval: the configured VPN entry alone did not satisfy it. After
Taylor enabled that extension, independent inventory readback changed to
**activated enabled**, and the CLI became ready for enrollment. The installer
now identifies this distinction and gives the exact settings path on failure.

Penelope's shared 1Password broker privately read the scoped reusable enrollment
key and sent it through authenticated SSH/stdin to the installer. Carter reached
**Running**, **online**, on the expected tailnet with DNS name
`carter.taile8fdd0.ts.net` and IPv4 `100.86.45.87`. An empty-stdin repeat succeeded
using the existing login; no key was needed again. The app start-at-login
preference is saved, and setup explicitly registers its user LaunchAgent rather
than relying on a preference alone.

Before switching Carter's shared endpoint, its tailnet SSH host key matched the
trusted LAN host. Authenticated SSH returned `carter` and `taylor`; the RFB
listener responded; Tailscale ping confirmed an encrypted peer path. `carter vnc`
then produced an authenticated shared desktop. Independent local socket
inspection confirmed Screen Sharing's established connection from Penelope's
tailnet IP to `100.86.45.87:5900`. The shared command default is now the verified
MagicDNS name, with self-connection guards retained.

On Taylor's subsequent explicit authorization and final confirmation, Carter's
node-key expiry was disabled in its admin-console device settings. Reloaded
server-side state showed **Expiry disabled / No expiry**, and the client reported
`key_expiry: null`. The node remains Running/online and authenticated SSH/VNC
checks pass. This applies to Carter only; the generic installer does not disable
other devices' expiry or change the enrollment key's separate expiration.
No physically off-LAN, logout, or reboot test was performed. Temporary installer staging and owned
test probes were cleaned up; the installed app and authenticated Screen Sharing
session are intentionally retained. No background resumption or monitor is
scheduled by this checkpoint.

## GUI onboarding and backend status

On Carter, CLI enrollment initially left the app's welcome flow visible. The
normal Mini Player also showed an off switch and no account while independent
CLI checks, peer traffic, SSH, and Screen Sharing proved the existing enrolled
connection was Running/online. The onboarding view's `macbook-pro` label did
not match the real device and was not an authoritative host identity.

Taylor authorized using Carter's own Codex CLI and configured computer-use
tools over SSH to resolve this. After verifying independent LAN SSH access,
the remote agent restarted only Tailscale, preserving credentials and profiles.
The app recognized the existing login; the optional tour was skipped. Native
UI readback then showed the normal Devices window, **Connected**, VPN switch
**on**, and `carter` at `100.86.45.87` under the existing account. Parent-side
SSH/VNC/backend checks passed afterward with expiry still disabled. No new
sign-in, device registration, or permission approval was needed.

For future diagnosis, a welcome screen alone does not prove missing network
authentication. Check the backend and actual connectivity before re-enrolling.
The vendor's [similar GUI/backend desynchronization report](https://github.com/tailscale/tailscale/issues/21753)
supports treating stale UI as a possible cause, not proof of this machine's
underlying cause. Avoid an automatic disconnect/restart on every setup run;
preserve healthy sessions and verify a separate control path before recovery.

Carter's CLI is `~/.local/bin/codex` and has its computer-use MCP configured.
An SSH-launched `codex exec` / `codex exec resume` can operate its native GUI.
Check the exact app/device target and stop other controllers before actions.
Use a narrow prompt, preserve permissions/credentials, and verify the resulting
UI and network independently. Do not infer the GUI host from the shell's
hostname alone.

Primary references:

- [Standalone macOS installation](https://tailscale.com/docs/install/mac)
- [CLI and authentication](https://tailscale.com/docs/reference/tailscale-cli)
- [Start-at-login policy](https://tailscale.com/docs/features/tailscale-system-policies#automatically-start-tailscale-when-the-user-logs-in)
