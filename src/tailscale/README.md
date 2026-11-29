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

The script sets the standalone app's documented `TailscaleStartOnLogin` policy
and opens it. The first **Network Extension / VPN approvals belong to the
person at the Mac**. Setup stops with an actionable message until onboarding is
ready; it never changes SIP, TCC databases, or approves authentication prompts.
`--install-only` installs/opens the app without reading any credential.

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
Gatekeeper checks passing. The scoped installer reused the app and configured
start-at-login. Carter's system extension inventory reports its exact signed
Network Extension as **activated waiting for user**. The bounded `--check`
reports that first-launch onboarding is pending; enrollment has not been claimed.
Penelope is currently Running on the expected tailnet, and the shared broker
successfully read the scoped enrollment item's metadata; no key was transferred
to Carter during this checkpoint.

Next step: approve Carter's Tailscale Network Extension/VPN configuration in
macOS. Then run the enrollment stage using the shared broker (or its private
stdin-over-SSH bootstrap transport), verify the actual assigned MagicDNS name
and IP, and switch Carter's shared endpoint only after authenticated SSH and
Screen Sharing pass over that address. Existing Carter commands retain the
verified LAN endpoint until then. Temporary installer staging and the owned
unbounded CLI probe were cleaned up; installed app, existing Screen Sharing
session, and both repositories remain intact. No background resumption or
monitor is scheduled by this checkpoint.

Primary references:

- [Standalone macOS installation](https://tailscale.com/docs/install/mac)
- [CLI and authentication](https://tailscale.com/docs/reference/tailscale-cli)
- [Start-at-login policy](https://tailscale.com/docs/features/tailscale-system-policies#automatically-start-tailscale-when-the-user-logs-in)
