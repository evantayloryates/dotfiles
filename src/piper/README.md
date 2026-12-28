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

### Proving recovery

`piper recovery` runs one read-only observation. For a supervised drill run
`piper recovery --samples 60 --interval 10` on Penelope. Each JSON line contains
a UTC timestamp. The exit status describes only the final sample. A normal
sample requires the expected account and hostname over a **fresh** SSH
connection, with no prompts, ControlMaster reuse, or acceptance of new host
keys. A failed network check stops the sample before connecting. A ready RFB
banner is not an authenticated desktop. This command neither runs in the
background permanently nor sends alerts. Never infer worker health from it.

After verifying the SSH host fingerprint independently and pinning the key,
run `piper ssh sh -s < ~/dotfiles/src/piper/baseline.sh` for a read-only
Mac inventory. Run as the worker owner locally as well if it is a different
user. Review the names of relevant jobs, then inspect their ownership,
restart conditions, dependencies and app-specific health without dumping
environment variables or job payloads.

Before disruptive tests, confirm local rescue coverage, preserve active work,
and record known-good configuration, power state and network identity. Run
one fault at a time. Observe loss independently, require three clean command
samples, check login and an approved no-op end-to-end worker probe, and
repeat after each fix. Never use an unverified SSH host key as a recovery
shortcut. Tests of the observer itself run with
`python3 -B ~/dotfiles/src/piper/test_recovery.py`.

### Screen Sharing and sleep on Piper

During provisioning, run `sh src/piper/screen-sharing.sh` on Piper from an
admin account. Like Carter, Piper advertises Standard only. Piper also sets
`RestoreMachineState=false` to avoid relocking on disconnect. This can leave
the physical desktop unlocked in the office. A deliberate lock can still
require credentials. Verify by closing the viewer and running `piper vnc`
again from Penelope. Confirm the same desktop appears without any clicks.

Taylor's two KeepAlive and RunAtLoad launch agents are com.kickoff.piper.awake
(`caffeinate -is`) and com.kickoff.piper.display (`caffeinate -dm`). Together
they cover Carter's `-dims`. Check `pmset -g assertions` on AC power for all
four assertions. These prevent idle sleep independently of session locking.
