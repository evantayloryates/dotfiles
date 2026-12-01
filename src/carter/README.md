# Carter server access

Future deployment work: [Carter supervisor and versioned application bundles](supervisor-brief.md)
captures the yates.live integration plan, repo ownership, and resume checklist.
The [resumed plan and smoke evidence](supervisor-plan.md) records the 2026-12-01
planning pass. The [trusted stub backend v0](backend/README.md) now implements
app-owned source collection, isolated development and production jobs; Plex
continues using its existing native supervisor.
Its synthetic launchd follow-up passed 13 crash/recovery checks locally and on
Carter, then removed every temporary job/process. Production Plex is unchanged.
Its signed-release/mutual-TLS follow-up passed21 checks on both machines. Real
GitHub CI is now connected to synthetic admission (30 contract/8 live/21 regression
checks per Mac). [Carter-local collection](ci/README.md) now has a dedicated
read-only GitHub App, non-exportable System Keychain identity, and9 passing
unattended admission/recovery checks. The InFrame v0 follow-up now verifies immutable app source from exact passing
master CI. Broader executable artifacts and Plex migration remain separate.
Production Plex is untouched.

Current work: [Media launch and playback experiments](media-launch.md) records the
Railway release interface, Carter verification, ownership, and experiment rollback plans.

`carter` is the Mac mini server on the home LAN. Its Wi-Fi DHCP reservation is
`192.168.1.185`, bound to `9a:90:fc:96:2c:62`. macOS Private Wi-Fi Address is
Fixed. The router reservation was saved and independently reloaded on 2026-11-29.
The command endpoint is now `carter.taile8fdd0.ts.net` (`100.86.45.87`) so the
same SSH/VNC commands work through the existing tailnet away from home.

This component provides remote access only. It installs no switchboard worker,
voice service, sudo exemption, legacy shared VNC password, or TCC bypass.

## Commands

From any client with this checkout, `~/dotfiles/bin/carter` works in scripts and
agent shells. Fresh interactive zsh sessions also get the `carter` path function;
bare `carter` changes to this directory, as bare `theo` does for switchboard.

```sh
carter setup                                   # once per client; creates/reuses ~/.ssh/carter, user taylor
carter public-key                              # public half to authorize on Carter
carter check                                   # SSH/RFB listeners and authenticated SSH; JSON, nonzero if incomplete
carter ssh                                     # interactive SSH
carter sh 'uname -m; uptime'                    # one intentional shell script, noninteractive
carter run /usr/bin/printf '%s\n' 'two words'    # preserves separate command arguments
carter status                                  # hostname, user, OS, uptime, disk and power settings
carter vnc --check                             # RFB listener only, opens no desktop
carter vnc                                     # opens macOS Screen Sharing; use Carter's account login
```

The SSH configuration is tracked here and explicitly selected with `ssh -F`.
It enables keepalives, uses only the per-client Carter key, disables agent and
port forwarding, and accepts a previously unseen host key while rejecting a
changed one. First contact therefore uses SSH trust on first use. Existing
`~/.ssh/config` is not modified. Screen Sharing credentials stay with macOS;
the CLI neither captures passwords nor handles authentication dialogs.

Every SSH/VNC entry point refuses a local hostname whose first component is
`carter` (case insensitive, including `carter.local`). It also resolves the
destination and compares it with all local interface addresses, refusing
loopback, unspecified, or local destinations. A Mac still named `Macmini` is
therefore protected too. Interface inspection failures refuse the connection.
These guards apply in the executable and through the interactive path function.

## Initial setup on Carter

Do this as the existing macOS account that should receive SSH access:

```sh
cd ~/dotfiles
git pull --ff-only
./bin/carter server-setup --rename
```

This explicit bootstrap requires Carter's reserved LAN address. It adds the
reviewed public keys in `authorized_keys/` to the current account's
`~/.ssh/authorized_keys`, preserves existing entries, sets private SSH file modes,
and prints the short username needed by clients. `--rename` requests normal sudo
authorization and sets ComputerName, LocalHostName, and HostName to `carter`.
Omit that flag to leave naming for a separate step. No general dotfiles installer
automatically executes this bootstrap or grants remote access.

Both the local server bootstrap and Carter's always-on profile also configure
Standard-only Screen Sharing, matching Theo. They merge the single boolean
`hostSettings.preventHighPerformanceConnections=true` into
`/Library/Preferences/com.apple.ScreenSharingServer` and verify it persisted,
leaving other host settings intact. A first change requests administrator
authorization; subsequent runs do nothing when it is already set. This removes
the Standard/High Performance selection at the host, including connections from
other clients. It does not save passwords or change allowed users. A new
connection must be tested after applying the setting; an already-open chooser
reflects the previous negotiation. See [Apple's host restriction](https://developer.apple.com/documentation/devicemanagement/screensharinghostsettings)
and [connection types](https://support.apple.com/en-ie/guide/mac-help/mchl1883115d/27/mac/27).

On 2026-11-29 Taylor authenticated the local always-on command on Carter.
Independent SSH readback confirmed the Standard-only boolean persisted. The old
Carter Screen Sharing window was closed and `carter vnc` opened a fresh session
directly without the type chooser. Its new shared-screen identifier and disabled
High Performance-only controls confirmed a new Standard session. This setting
is applied and verified; the FileVault/login decision is separate.

In **System Settings > General > Sharing**, enable **Remote Login** and
**Screen Sharing**, allowing the intended account. Keep normal macOS account
authentication. Authentication, macOS permission approvals, and the first Screen
Sharing login are human steps; do not change SIP or write TCC databases.

On the client, run `carter setup` and `carter check`. Carter's confirmed short
username is `taylor`; use `--user` only to override it for a different account.
Before declaring the setup established, verify an actual remote command returns
Carter's hostname/user and verify the intended Screen Sharing desktop. An open
RFB port alone is not an authenticated graphical session.

## Other clients and network scope

Each client runs `carter setup` and retains its own private key outside Git.
Authorize only its public key on Carter. A reviewed `<client>.pub` file can be
added to this directory's `authorized_keys/`, published, and installed by rerunning
`carter server-setup` on Carter. The initially authorized client is Penelope.
An existing key with restrictions is preserved without appending an unrestricted
duplicate. Removing a public key from Git does not revoke an already installed
key; revocation requires an explicit server-side change.

Shared, non-secret defaults live in `host.json`; client overrides live in
`~/.config/carter/config.json` and are set with `carter setup --user ... --host ...`.
The shared username is `taylor`, confirmed by an authenticated command on Carter.
Never put passwords, private keys, or Tailscale auth keys in this component.

The default endpoint is **Tailscale MagicDNS**. Clients must be connected to
Taylor's `taile8fdd0.ts.net` tailnet and have their account key authorized on
Carter. General macOS dotfiles setup now runs the [broker-backed Tailscale
installer](../tailscale/README.md). For deliberate LAN-only troubleshooting,
`carter setup --host 192.168.1.185` saves an explicit local override. Running
`carter setup` on new clients follows the shared tailnet endpoint; older clients
with an automatically saved LAN default migrate to it, while deliberate
`host_explicit` overrides remain unchanged. No router port forwarding is needed
or configured.

## Verification checkpoint — 2026-11-29

Router reservation and matching fixed Wi-Fi address: verified. Taylor completed
the server bootstrap, authorized Penelope's public key for `taylor`, and enabled
Remote Login and Screen Sharing for Administrators. No rename was needed: all
three macOS names were already `carter`.

Penelope's `carter setup --user taylor` and `carter check` passed: SSH and RFB
listeners responded, and authenticated SSH succeeded. A real remote command
returned hostname `carter`, user `taylor`, LocalHostName/ComputerName `carter`, and
IP `192.168.1.185`. Running `carter check` on Carter itself refused self-connection
before attempting SSH/VNC. Remote command argument quoting also passed a live
check. `carter vnc` opened the expected macOS account sign-in prompt for
`taylor@192.168.1.185`. Taylor completed first-login authentication; native GUI
inspection then confirmed a Screen Sharing window titled `carter`, its active
shared-screen surface with Control Screen enabled, and the rendered Carter
desktop. No remote application input was needed for this verification. No
background jobs are owned by this setup; the authenticated Screen Sharing window
is intentionally retained for Taylor. SSH and desktop access from Penelope are
established on the home LAN. This checkpoint is not a running monitor.

Tailscale follow-up: Taylor completed the separate Network Extension approval.
The existing shared 1Password broker privately supplied the reusable enrollment
key over authenticated SSH/stdin; Carter joined the expected tailnet as
`carter.taile8fdd0.ts.net`, IPv4 `100.86.45.87`. Its SSH host key matched the
previously authenticated LAN host before connecting through MagicDNS. Authenticated
SSH returned `carter`/`taylor`, and the VNC listener responded through that same
tailnet endpoint. An authenticated desktop was also rendered, and independent
socket inspection confirmed Screen Sharing was connected to `100.86.45.87:5900`.
Tailscale ping confirmed an encrypted peer path. A repeated
installer run with empty credential input succeeded using the existing login,
proving no enrollment key was needed on the healthy second run. Taylor then
explicitly authorized disabling Carter's node-key expiry. The admin console
persisted **Expiry disabled / No expiry** after reload, and Carter's client
reported `key_expiry: null`; authenticated SSH and VNC listener checks still
passed. The reusable enrollment key's separate expiration is unchanged. A physically
off-LAN test has not been performed. Post-reboot verification is recorded below.

Tests: `python3 -m unittest discover -s src/carter -p 'test_*.py' -v`.

## Quiet server role

Carter's full `install.sh` now selects a host-scoped server role. It retains the
Codex CLI/Computer Use runtime, 1Password broker, Tailscale, Karabiner, the small
login-time key-repeat tuning job, and the tested always-on/login/lock setup.
Karabiner is an explicit required exception: its existing remapping configuration,
driver permissions and both original background helpers remain enabled. It skips
unneeded workstation app installation, automatic
project cloning, desktop workspace opening, workstation defaults scripts and
workstation LaunchAgents. Existing apps, files and recordings are preserved.
The static `assets/wallpaper.webp` wallpaper is retained for a familiar remote
maintenance desktop, and the idempotent wallpaper installer also runs on Carter.
Spotlight indexing, exclusions and its keyboard shortcut are outside this role.

```sh
python3 ~/dotfiles/src/carter/server_mode.py apply
python3 ~/dotfiles/src/carter/server_mode.py audit
python3 ~/dotfiles/src/carter/server_mode.py verify
carter maintenance start
carter maintenance status
carter maintenance end
```

`apply` snapshots only changed preferences/startup policies under the private
`~/.local/state/carter-server-mode/` directory, suppresses UI sounds/animations,
disables Hot Corners/widgets/Stage Manager/recent Dock suggestions, and disables
future startup of named workstation jobs. It unloads idle jobs and the passive
resource sampler; active recordings/diagnostics are explicitly deferred. It does
not kill apps, delete data, stop the broker, or restart Dock/Finder during work.
Karabiner is an explicit server-role exception: both original background helpers,
its configuration and driver permissions stay enabled. The existing one-shot
`com.taylor.keyrepeat` login tuning is retained too. This preserves the custom
keyboard UI for remote maintenance. Spotlight/indexing is untouched.
`restore` restores the saved preference/startup policy while preserving later
user edits; it does not start cleanup jobs. No cleanup script is invoked.

The generated `Carter-Quiet-Server.mobileconfig` uses Apple's manually installable
Notifications and Restrictions payloads. It suppresses notifications for audited
app bundle IDs (including a silent test app) and disables unused Handoff,
AirDrop, AirPlay Receiver, Universal Control and iPhone Mirroring. It preserves
screen capture/Computer Use, SSH and Screen Sharing. Install/review it through
System Settings > General > Device Management; generating the file is not
installation. New app IDs need a refreshed profile. Arbitrary app windows,
authentication prompts and mandatory OS notices are not ordinary notifications.
The silent `notification-probe.swift` app reads its own notification settings;
it never requests permission or posts a notification.

Focus/Siri/Screen Time, cloud sync, full OS update installation and backup
frequency need current-version UI verification. Keep automatic security/system
data updates and app security updates enabled; schedule full OS installations.
No backup destination is created or erased by this role. Carter has no Switchboard
worker to migrate, and its working GUI Tailscale session remains necessary.

Optional diagnostics can be launched with `carter maintenance start --service
resource-monitor` (or `screen-recorder`/`focus-monitor` if already installed).
Repeated starts preserve running PIDs. Ending maintenance restores future quiet
startup; running tools are reported as deferred rather than forcibly killed.
Ordinary maintenance does not require starting any diagnostic service.

Penelope's external observer is installed with
`python3 ~/dotfiles/src/carter/observer.py install`. It checks cheap SSH/RFB probes
and SSH authentication every 60 seconds, with narrow deeper health checks every
15 minutes or after a reboot/failure. It uses no model. Three failures trigger
an operational notification on Penelope; two successes confirm recovery. Local
tailnet loss/observation gaps are tracked separately. It never opens VNC, restarts
anything, relocks a maintenance session, or sends email/iMessage. The observer
cannot run on Carter. A sleeping/offline Penelope cannot provide continuous
coverage; status and the last 50 transitions are kept locally.

### Quiet-server configuration verified — 2026-11-29

On macOS 27.2.1, Taylor approved the Carter Quiet Server profile through the
normal administrator dialog. Reopened Settings showed representative Notes,
Messages and Chrome notification switches Off and managed. Independent profile
readback matched all 94 audited app IDs and all five restrictions. The silent
probe reported notification authorization denied, with alerts/sounds/badges
unavailable; it never posted a notification on Carter.

Native Settings readback verified Focus device sharing off (Taylor confirmed no
active Focus), Siri/suggestions off, Screen Time activity/device sharing off,
Stage Manager/widgets/iPhone widgets off, disabled Hot Corners, a static Black
wallpaper, no startup chime or UI/alert sounds, and no automatic Spaces reorder.
Taylor subsequently requested the familiar dotfiles wallpaper instead of Black;
`assets/wallpaper.webp` is the current choice and the setup script preserves it.
Full macOS automatic installation is off; update downloads, security/system data,
Background Security Improvements and App Store automatic updates remain on.
No backup destination was configured and none was created or erased.

Consumer iCloud synchronization is off on Carter. Taylor explicitly approved
removing the synchronized local Notes, News and Stocks copies through their
normal dialogs; their cloud originals remain. iCloud Drive was disabled with a
local archive retained at `/Users/taylor/iCloud Drive (Archive)` (8,323,968 KiB,
about 8.5 GB at verification). Do not delete that archive as setup cleanup.
Messages and FaceTime are signed out on Carter. The Mac's Apple Account,
Passwords & Keychain and Find My Mac remain enabled.

Five installed optional jobs are disabled/unloaded: MCP token reporting, Docker
pruning, storage retention, Claude temporary-file cleanup and the passive agent
resource sampler. No cleanup ran and no active recording was killed. Optional
smart-record registration was retired while other Codex registrations were
preserved. Taylor explicitly retained Karabiner: both original background
helpers were verified On/running after reopening Settings, and keyboard tuning
remains enabled. Existing keyboard configuration and driver permissions were
preserved. No physical key-by-key remapping test was performed.

Penelope's observer is installed with a 60-second launchd interval. Its smoke
notification was accepted and found in Notification Center; banner display and
click behavior were not observed. It adds no notification service to Carter.
The live settings evidence is kept privately on Carter in
`~/.local/state/carter-server-mode/ui-verification.json`; saved baseline and
profile files remain there for audit/restore. New apps or an OS upgrade warrant
another profile/UI audit.

### Quiet-server reboot regression — passed 2026-11-29

The final normal SSH restart changed boot epoch `1795986372` to `1795986512`.
Carter automatically logged in as `taylor`, then the actual screen-state helper
reported locked without another password entry or manual unlock. The lock agent
ran once/exited 0. Caffeinate and the broker were running, and Tailscale returned
Running/online with no node-key expiry. Authenticated tailnet SSH and the RFB
listener passed, along with the complete always-on check.

Karabiner's profile was readable, its configuration matched the repository,
and its core, console-user and virtual HID services were running. Keyrepeat ran
once/exited 0 and remained enabled. No Karabiner configuration or driver
permissions changed; no physical key-by-key remapping test was performed.
All five optional jobs stayed disabled/unloaded, the complete installed profile
matched, and a fresh silent notification probe reported authorization denied.
Penelope's observer returned healthy with the new boot lock verified.

Chrome, Ghostty and Terminal were running before the regression; all stayed
closed after the corrected restart. Messages, FaceTime, Notes, App Store and
System Settings were also absent. The first plain-command regression had
restored apps despite the saved preferences. Carter's installed
`/System/Library/CoreServices/System Events.app/Contents/Resources/SystemEvents.sdef`
explains why: `restart` has an optional boolean `state saving preference`; if
omitted or false, state is always saved. The corrected command below includes
`with state saving preference` to honor the no-restore policy. The role also
disables launch-side restoration; these private preferences warrant another
regression after an OS upgrade. Apple's supported user-facing control remains
[Reopen windows when logging back in](https://support.apple.com/en-gb/102318).

A repeated role apply preserved core job PIDs/run counts and the saved baseline.
42 Carter tests, four MCP-registration tests, shell syntax and Swift typecheck
passed during implementation. Final evidence is kept privately on Carter in
`~/.local/state/carter-server-mode/reboot-verification.json`; the UI checkpoint
has no pending setup actions. Carter was left locked and online. This was a
normal reboot test, not an actual power-cut or physically off-LAN test.

## Plex on Carter

Carter runs native Plex Media Server 1.43.5.11079-b3b13e506, enrolled in Taylor's
existing Plex account. The official download checksum, code signature and
Gatekeeper assessment passed. Plex's database stays on the internal SSD; media
stays on the external APFS `Media` volume (UUID
`064B4C1E-F2A7-43DA-ACA0-781C35D58B12`). Only these roots are configured:

| Library | Media directory |
| --- | --- |
| Movies | `/Volumes/Media/plex-media/cinemas` |
| TV Shows | `/Volumes/Media/plex-media/series` |
| Adult (Other Videos / local Personal Media) | `/Volumes/Media/plex-media/adult` |

Taylor explicitly opted the Adult root into indexing on 2026-11-30. It uses the
local Personal Media agent without online title matching, excludes home/global
search recommendations, and disables video preview thumbnails and trailers.
Its contents are never opened or used for playback smoke tests; verification
uses directory/configuration metadata and aggregate item counts only. No media
files are deleted or moved.
Four stale Penelope library definitions were removed through Plex's library API.
Their prior database and preferences are retained privately at
`/Users/taylor/.local/state/carter-plex-migration/20261129T214918Z/` on Penelope.
The old Penelope server started for that cleanup was stopped; its app is retained.

On Carter, reapply/check the opted-in service with:

```sh
python3 ~/dotfiles/src/carter/plex.py setup
python3 ~/dotfiles/src/carter/plex.py check
```

`setup` is Carter-only and validates the mounted volume UUID. It preserves exact
existing libraries and rejects ambiguous/conflicting layouts before creating any
library. It downloads the signed official app only if absent; native sign-in and
macOS permissions remain separate. The already-enrolled server uses its native
private preferences, with no tokens/passwords in Git, process arguments or check
output. The one-time claim followed Plex Inc's claim/exchange mechanism; account
identity was checked against the scoped Personal-vault login using the shared
1Password broker. No account password or subscription was changed.

`com.taylor.carter-plex` starts the native app at Aqua login and supervises it via
`open -g -W` with launchd KeepAlive. Reapplying setup preserves a healthy service
PID/run count and does not interrupt playback. Changed loaded definitions are
reported as deferred until a later login. The normal dotfiles installer reapplies
Plex only after its private `~/.local/state/carter-plex/configured.json` opt-in
exists; it does not add Plex to other Macs. Automatic/partial scans and an hourly
fallback scan are enabled. Automatic library-trash emptying and file deletion
through Plex are disabled, so a disconnected drive does not purge the catalog.
Hardware acceleration remains enabled with the existing Plex Pass.

Public Remote Access, automatic router publishing, Plex Relay and DLNA are off.
No unauthenticated LAN/tailnet allowlist is configured. Plex account and library
permissions still apply. The deployed yates.live gateway reaches Carter over a
tagged Tailscale identity restricted to TCP32400; clients need no VPN. Plex still
uses its account/metadata services. Current release and playback evidence is in
[the Media launch checkpoint](media-launch.md).

After the authenticated public gateway is deployed and verified, explicitly opt
in to its native Plex discovery advertisement on Carter:

```sh
python3 ~/dotfiles/src/carter/plex.py gateway
```

This idempotently appends only `https://plex.yates.live:443` to Plex's custom
server access URLs, preserving other entries. It first verifies normal public
HTTPS and anonymous JSON401 without sending a native credential. Explicit443
avoids Plex inheriting Remote Access's32400. It neither enables router mapping
nor changes Remote Access, Relay, security or library grants. Native discovery
and playback require separate client verification; `check` reports only whether
the advertisement is saved. Reapplying ordinary setup preserves that setting.
Rollback removes only this URL from `customConnections`, retaining other URLs.

The Verizon router blocked Plex's dynamic private-IP DNS response. Its existing
DNS settings now contain one exact local record:
`192-168-1-185.98710cb861544e1ca739671dd3853ef2.plex.direct` → `192.168.1.185`.
DNS rebinding protection remains enabled with no broad IP exception; no port
forward was added. Both router/system DNS and HTTPS certificate validation
passed. If Plex's certificate hostname changes, re-audit this exact record.
The hosted public-origin web app can also require browser local-network access;
the server's own encrypted Plex Web app works directly at
[local Plex Web](https://192-168-1-185.98710cb861544e1ca739671dd3853ef2.plex.direct:32400/web/).

On 2026-11-29, Taylor approved Plex drive/local-network permissions and finished
sign-in. The scan found 63 movies and five TV series. Fantastic Mr. Fox (PG)
played locally on Carter to 0:35 with changing frames, then streamed over HTTPS
to Penelope to 1:03 with 1,525 decoded frames at 1920×1038, no video error, and
H.264/AAC media. Both players were stopped. The test film's previous progress and
watch count were restored and verified. No adult media was tested. Mobile/TV
playback was not manually exercised; the Shield was asleep. 47 Carter tests and
shell syntax passed. Repeated setup created no duplicates, changed no settings,
and preserved the supervisor PID/run count. The quiet-server profile update
finished and independently matched all 95 audited app IDs, including Plex.
Taylor's `hmmm.png` showed the normal installed profile; no further approval was
needed. New Carter Movies/TV Shows sources were pinned in Plex Web, and the stale
Penelope Movies source was unpinned.

The final reboot changed boot epoch `1795987202` to `1795990259`. Without any
password entry/unlock afterward, the console automatically became `taylor` and
locked; Plex's launchd supervisor ran once and stayed running. The expected Media
volume mounted with its correct UUID, all 63 movies/five series remained, and a
real media byte-range read after reboot returned HTTP 206 / 4096 bytes. Full Plex,
quiet-server and always-on checks passed; authenticated tailnet SSH/RFB returned.
Karabiner's core/HID services, readable profile and unchanged repository-matching
configuration passed. Final sanitized results remain privately on Carter in
`~/.local/state/carter-plex/verification.json`. Carter was left locked and online.
No actual power-cut or physically off-LAN streaming test was performed.

Primary references: [Plex installation](https://support.plex.tv/articles/200288586-installation/),
[secure connections](https://support.plex.tv/articles/206225077-how-to-use-secure-server-connections/),
[Remote Access](https://support.plex.tv/articles/200289506-remote-access/),
[library API](https://developer.plex.tv/pms/), and
[Plex Inc claim exchange](https://github.com/plexinc/pms-docker/blob/master/root/etc/cont-init.d/40-plex-first-run).

## Unattended power recovery

`install.sh` applies `src/carter/always_on.py --lock-on-login` only when the
Mac's LocalHostName is `carter`. Run it locally on Carter as `taylor`:

```sh
python3 ~/dotfiles/src/carter/always_on.py --lock-on-login
python3 ~/dotfiles/src/carter/always_on.py --check
```

The profile disables AC idle/system/display/disk sleep, enables wake for network
access and restart after power failure, disables Power Nap and automatic logout,
and preserves existing wake schedules. Sudo authorizes the power settings,
any nonzero automatic-logout delay, and the Standard-only Screen Sharing setting.
`--user-only --lock-on-login` installs
the user services without administrator authentication.

macOS already supplies `/usr/bin/caffeinate`; no third-party app is needed.
The `com.taylor.caffeinate` user LaunchAgent runs `caffeinate -dims` at login and
launchd restarts it if it exits. Repeating setup preserves a healthy running job.
The user's screen-saver idle timer is set to zero. Manual locking remains
available and the desktop lock does not log out the account or stop services.

For automatic cold-boot recovery, Taylor chose **FileVault off, automatic login
as taylor, then immediately lock the desktop**. FileVault and automatic login
are human-authenticated macOS settings: the installer never collects, stores or
passes a login password or turns FileVault off. Confirm them in System Settings
and keep the Lock Screen password requirement immediate. Without FileVault,
the login password/desktop lock does not provide equivalent protection for
stored data against physical access or theft. There is also a brief interval
between automatic login and the lock agent starting; this is not a pre-login
security boundary. Avoid storing unnecessary sensitive data on this server.

The once-per-Aqua-login `com.taylor.carter-lock-on-login` agent runs a small
locally compiled helper. It uses macOS's private `SACLockScreenImmediate` API,
verifies `CGSSessionScreenIsLocked`, and retries failures every 15 seconds.
There is no GUI scripting or Accessibility grant. Setup verifies API presence
without locking the active desktop and leaves the agent for the next login.
An actual lock and restart test passed on 2026-11-29. The API is private and
could change in a macOS upgrade, so recheck it after OS updates.

Carter is `Macmini9,1` (M1, 2020). It supports restart after an unexpected power
failure, but not the newer “Always start up when power is connected” feature
available on newer Macs. Do not shut it down deliberately expecting a smart
plug power cycle to restart it. A UPS that cleanly shuts it down can have the
same limitation. Do not disable security updates to avoid restarts.

### Verified restart recovery — 2026-11-29

Taylor approved FileVault off and completed the macOS authentication dialogs for
automatic login and the immediate lock-screen password requirement. Independent
SSH readback and Users & Groups confirmed automatic login as `taylor`.

For quiet-server restarts, use this normal logged-in-session command over
authenticated SSH so the no-restore preference is honored:

```sh
carter run /usr/bin/osascript -e 'tell application "System Events" to restart with state saving preference'
```

`sudo -n /sbin/shutdown -r now` required a password in that SSH session; the
normal user-session command above succeeded without changing permissions or
requiring another password. This is an intentional restart command, never an
installer step. Observe normal app shutdown prompts; do not force-discard work.

The restart test passed without any password entry or manual unlock afterward:

- Boot epoch changed from `1795926026` to `1795981418`; LAN SSH was observed
  unavailable during the restart and then returned.
- Console owner became `taylor` automatically. The lock agent ran once and
  exited with code 0; `CGSSessionScreenIsLocked` was true. A fresh Standard
  Screen Sharing session visibly showed Taylor's password-protected lock screen.
- `com.taylor.caffeinate` started once and was running. Its four sleep assertions
  had also been verified before restart, along with repeat-install idempotence
  and automatic process replacement after termination.
- Tailscale's app-start agent ran once and exited 0; the backend was Running,
  online at `100.86.45.87`, with `key_expiry: null`. Authenticated SSH and the RFB
  listener passed through `carter.taile8fdd0.ts.net` after restart.
- FileVault remained off; automatic login remained `taylor`; screen-lock delay
  remained immediate; the entire `always_on.py --check` passed. Persisted AC
  settings: sleep=0, displaysleep=0, disksleep=0, powernap=0, womp=1,
  tcpkeepalive=1, autorestart=1. Standard-only Screen Sharing remained enabled.

The console was initially unlocked while macOS finished starting Aqua login
agents, then the lock helper ran. This is post-login locking, not a guarantee of
an inaccessible desktop throughout startup. The Mac was left locked. No actual
power-cut, prolonged outage, deliberately powered-off startup, or physically
off-LAN test was performed; the test proves normal reboot recovery and service
startup, while the saved power-failure setting provides the outage policy.

Primary references: [Apple automatic login](https://support.apple.com/en-gb/102316),
[Apple Energy settings](https://support.apple.com/en-za/guide/mac-help/-mchlp1168/mac),
[supported power-connect startup models](https://support.apple.com/en-gb/125517),
and [Chromium's login.framework integration](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/base/mac/login_util.cc).
