# Piper

Use the Kickoff Tailscale profile on Penelope. The launcher verifies the network
and tagged peer before connecting. It never switches your personal profile.
The CLI and interactive zsh path function use the same executable. Bare
`piper` changes to this directory in a fresh interactive shell.

- `piper vnc` raises an existing Piper window or opens Apple Screen Sharing.
  Use Standard, Registered User, taylor, Log in as yourself. Never request
  access to the physical display. The helper only handles recognized prompts.
  Like Theo it keeps the app resident and enables scaling. On a new client,
  save the login in Keychain if appropriate. Update the saved VNC password
  for 100.83.162.46 when rotating the account password.
- `PIPER_BACKGROUND=1 piper vnc` checks for a window without activating it.
  Agents should operate in the background unless Taylor needs to give input.
- `piper vnc --check` probes RFB without opening a desktop. `piper check`
  checks both RFB and SSH protocol banners, not authenticated access.
- `piper ssh` opens an OpenSSH shell. `piper ssh whoami` runs a command.
  Requires Remote Login and this client's authorized ~/.ssh/piper key.
  Compare the server Ed25519 fingerprint by voice before accepting it.
- `piper public-key` prints only ~/.ssh/piper.pub.

The standalone Tailscale app requires a local login after restart. The
tailnet policy does not filter the office LAN. Keep host filtering enabled.
