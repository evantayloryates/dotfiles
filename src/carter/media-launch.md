# Media launch and Carter playback experiments

Checkpoint: 2026-11-29. **Release in progress; production usability is not established.** The larger [supervisor and application bundles plan](supervisor-brief.md) remains deferred.

## Ownership and selected release

Taylor authorizes the first production path: viewers → `plex.yates.live` HTTPS → existing shared Railway gateway → server-side Tailscale → Carter Plex. `media.yates.live` is the human entry. One Media app/grant model; no client VPN and no second Railway service.

- Implementation worker: Codex chat `01a2293e-c9ad-7c50-b70a-a6a0ea9f77f9` (carter: yates.live), worktree `/Users/taylor/src/github/yates.live-media`. Owns yates.live source, exact-revision tests, Railway delivery, production Media/Plex DNS, and app-owned checkpoint `apps/media/README.md`.
- Coordinator: Codex chat `01a1178d-fc2e-78f0-b55a-3690b5706ed3`, dotfiles/Carter operations, tailnet policy, live-server verification, and independent experiments. Coordinate narrow windows before shared Plex settings or live rescans change.
- Product: exactly `user` and `admin`, plus existing Root override. Users read/stream all configured libraries; only admin/Root rescan allowlisted libraries. Verify Plex identity possession and stable linkage; reconcile real Plex shares with Media grants, including revocation. Never send owner credentials to viewers.


## Revised v1 rollout decision — 2026-11-29

Taylor explicitly authorizes deployment on the existing strong local/CI/private-transport signals, with owner-account smoke testing **after deployment** using his Evan Taylor Yates account. Non-owner identity, real phone/TV playback and revocation experiments are post-deploy validation, not deployment blockers. This supersedes older references below that made those tests hard launch gates. Repository-required exact-revision checks, fail-closed identity/grants, secret separation and reversible shared-gateway rollout still apply. Deployment is not evidence of playback usability; report each observed outcome separately. No account grants may be guessed from the display name.

Worker acknowledged this change and is executing PR/release/host enablement. PR30 required CI passed at `9e9b9e0`; database/migration, all required Media/tailnet variables including management credential, and additive Clerk human-origin setting are staged without deployment. New source revisions still need repository-required checks. Coordinator rechecked Carter: ready=true, expected mount, settings_match=true, Movies63/TV5, PMS PID539/run1 unchanged. No additional Carter mutation is running.


### Production rollout and first owner-browser smoke

PR30 merged as `b337eca5ba42b41921d9f1b4e6ebc74557826e08`; exact trunk required CI passed (run46338856555), exact local image `sha256:4262c39c0f9c02a1299dd07d6020c7871ba69a3a879b1665c5b98921721c4f6b`. Railway deployment `1fbe016b-d6ed-497d-8930-694fdd41f9e6` succeeded with Media initially disabled. Existing app routes and anonymous Root denial passed. Worker then enabled Media on the same shared service, preserving prior `ENABLED_APPS=root,pods,mam,david,jobs,kate,pics` and previous deployment as rollback inputs. Exact Plex host became DNS-only to Railway; launcher, anonymous JSON401 and Plex Web handoff verified by worker. Carter sees one online `tag:media-gateway` peer `yates-media-gateway`; peer presence is not media-throughput proof.

First coordinator browser smoke observed the real Media shell but sign-in returned to the generic hub. PR31 fixed the missing Clerk return address; exact master `9bfde32e737c1019f7dadf544c578ae039e57d63` passed required trunk CI46339872370 and Railway deployment `18de8aab-ac0c-46b3-9947-bd4d0ff0c6c5` succeeded. Coordinator then observed accounts sign-in returning correctly to Media, but the app still showed its catalog401 sign-in branch. No user grant or account link was changed. A separate fresh hub tab eventually displayed dynamic My apps (Root source requires successful signed-in `/api/me`), while Media still showed sign-in after reload.

Diagnostic corrections: the hub footer Taylor Yates is static and not identity proof. The IAB read-only evaluator lacks standard page globals (`performance` absent), so false `window.Clerk` booleans are inconclusive and must not diagnose SDK failure. DOM/public config facts remain observed: publishable key present and `https://clerk.yates.live` origin; injected SDK script reference present. No secret/cookie/token was inspected or emitted. Worker PR32 added safe token/no-token rendered states; exact `6f9876b68a27dfbaff1673c0357763144bea26d2` deployed successfully as `8b268eda-e2db-4a3b-89d7-dea35b87fbd1` after trunk gate46340835920. UI established no browser token. PR33 expanded initialization status; exact `4f08ebde09636f8a0488c8ae8ad6efb0a0d14eae` deployed successfully as `a428a505-c70c-441e-94dd-005496ab9d7b`, trunk gate46341412429. UI then established sign-in initialization failure. Worker isolated the actual cause without another diagnostic release: credentialless Clerk FAPI `/v1/client` returned403 `subdomain_not_allowed` for Media origin, versus200 for root. Backend authorized parties and frontend allowlist are separate settings.

Worker used documented Clerk `PATCH /v1/instance` to add only exact `media.yates.live`; independent readback retained enabled=true and all six prior hosts (seven total), and FAPI Media-origin request changed to200. No broader wildcard or Plex origin was added. Coordinator browser then successfully showed **Media libraries · Plex is ready**, Movies/TV Shows, admin management and rescan controls. This is actual authenticated Media/root-override and private Carter readiness evidence, not playback proof.

Coordinator started the real Connect Plex PIN flow, reaching Plex's authentication/security-alert page for yates.live Media with requesting Railway gateway in Ashburn. Action-time browser confirmation requested from Taylor before the new account authorization; no management token or guessed identity was used. Tab6 preserved as handoff. Non-owner/native/revocation remain post-deploy tests, not deployment blockers. Playback still unverified; next steps are approved owner linking and coordinated actual Media admin rescan. No Carter settings or public test mapping changed.


### Actual Media Root management smoke

Worker confirmed no conflicting mutation. Coordinator used a separate authenticated Media browser tab while preserving pending Plex authorization. Carter preflight: activities0, scannerfalse, Movies refreshing0 and scannedAt1796002701. One **Rescan Movies** UI click returned visible **Rescan accepted.** One Check status click still showed accepted; no completion was claimed. Independent Carter monitor observed Movies `scannedAt` advance1796002701→1796006444; this fast scan did not expose refreshing1/activity in sampled observations. Acceptance plus timestamp advancement is evidence of the actual public Media→Railway→tagged Tailscale→Carter management effect, not every-file validation, ordinary-user denial or playback.

Final Carter ready=true/settings_match=true, same PMS PID539/run1, Movies63/TV5. No TV mutation, share, grant or Plex settings change. Monitor exited and management tab9 closed; original router tab and pending Plex PIN authorization tab6 preserved. No coordinator mutation remains running. Deployment is complete and authenticated Media/admin readiness is verified; Plex account authorization/playback and broader post-deploy tests remain pending Taylor's action-time approval.

## Connection contract

- Carter Tailscale IP: `100.86.45.87`, MagicDNS `carter.taile8fdd0.ts.net`, TCP `32400` only.
- HTTPS SNI/Host: `192-168-1-185.98710cb861544e1ca739671dd3853ef2.plex.direct`. Normal trust-store validation passed over the tailnet IP, TLS 1.2.
- PMS machine ID: `ffee57b25e16d1755ffa883fccfcd9c6803d4a29`.
- Numeric library allowlist: Movies **2**, TV Shows **1**. Safe PG test: Fantastic Mr. Fox, rating key **465**. Adult-labeled material stays unindexed and outside tests.
- Railway interface agreed with worker: userspace tailscaled, loopback HTTP CONNECT proxy, TLS to Carter with the SNI above. Proposed variables: `TS_AUTHKEY`, `MEDIA__PLEX_UPSTREAM_URL`, `MEDIA__PLEX_TAILNET_IP`, `MEDIA__PLEX_LIBRARY_IDS`, `MEDIA__PLEX_MANAGEMENT_TOKEN`.
- Viewer requests use only that viewer's validated Carter resource token. Account tokens and server resource tokens are distinct; native token handling must be observed, not inferred.
- Management token remains server-side and confined to authorized rescan routes. No dedicated non-owner management credential exists; the native owner-scope credential is privately brokered for application-confined rescan/activity and must never substitute for viewer authorization.

## Implemented and verified state

| Area | Implemented or locally tested | Live verified | Pending |
| --- | --- | --- | --- |
| Carter baseline | Existing native Plex setup and launchd supervision | PMS 1.43.5.11079, same PID539/run1, expected drive mounted, Movies63/TV5, SSH/VNC work | Public playback and native discovery |
| Private transport | Exact `be16ca2` shared image built; tagged userspace container CONNECT/TLS passed | Private Carter TLS validated; missing/invalid-token catalog401; earlier 8MiB plus four parallel1MiB authorized ranges passed | Actual Railway runtime, sustained public playback and native clients |
| Tailnet policy | `tag:media-gateway` admin-owned; only Carter TCP32400; embedded allow/deny tests | Tagged container reached32400; Carter22/5900 and another peer32400 timed out; saved policy/tests reloaded | Timeouts do not isolate which layer denied; production workload still pending |
| Enrollment | Reusable ephemeral-node key with gateway tag, description `YatesMediaGateway` | 1Password readback matched; disposable tagged container reached Running; key expires **2027-02-27** | Production Railway enrollment and renewal process |
| yates.live | Worker implementing real account/resource-token, PIN link, transport and authorization adapters; local fixture baseline exists | No real Media production release verified | Real identity/grants, Plex share reconciliation, exact-head gates, deployment, permitted/denied/revoked clients |

Worker dependency handoff: clean local `ety/media-poc` at **63eeadb**, a documentation checkpoint after tested source **be16ca2**. Not pushed/deployed. Media28/28 and earlier gateway17/17 checks pass. Exact `be16ca2` image: `sha256:aad01797fcc0c2bdb3f63cca2895b00e4b65e3d30848919453c3d8c5492e7710`. The disposable container consumed the broker credential through stdin, reached Tailscale Running with `tag:media-gateway`, and used the app's fixed CONNECT/TLS transport to Carter. Missing and deliberately invalid tokens returned401 without catalog/media. Non-allowlisted connection attempts timed out; this is observed failure, not proof of the specific denying layer. Container auto-removed and its nonsecret probe script was removed. No Railway runtime, DNS, real share, grant, media or rescan change by the worker.

The source has PIN linking, current-grant checks, server-token fingerprints, CONNECT/TLS, constrained part/range/timeline routes and rescan. Native protocol behavior remains unobserved. Rebuild/check the eventual exact release revision; avoid repeating unchanged builds while required live inputs are absent.

Plex's supported UI offers an operator-run share/removal fallback; automatic Plex share provisioning and revocation remain unimplemented. The fallback is a candidate for Taylor to evaluate, not an adopted replacement for the release requirements. For a Media-granted, PIN-verified non-owner, the operator would grant Carter Movies2/TV1 in Plex Web → Settings → Manage Library Access, have that user accept, and verify both IDs via the viewer's own Carter server token. Removal would require the same UI's actual share removal plus401/403 or absence of both IDs using that same viewer token, and observed native/off-LAN revocation timing. An invitation toast or `revocation_pending` cannot establish completion. The detailed procedure is app-owned in `apps/media/docs/connectivity.md`.

Enrollment-key expiry affects future enrollments even though tagged node-key expiry is disabled. Arrange renewal before that date; do not reuse the preexisting unrestricted personal key. No key/token values belong in this checkpoint, logs, Git or chat.

Credential handoff completed through the shared broker: Personal account `7VFHSPIKIVERNPF7AU5VCUIJII`, verified reference `op://ic3xdwmtaekbrxummdmovsojwe/6w4zjuhzkg5gepq5fs6qyzektm/credential` (`Tailscale Railway Media Gateway`). Taylor supplied it as `TEMP_TS_KEY` in his ignored local `.env`; source was left unchanged and he was told the entry can now be removed. The worker completed scoped ephemeral-container enrollment and read-only Carter TLS/unauthenticated-denial probes as recorded above. Verified viewer, sharing, native playback and revocation gates remain open.


Version-one preparation advanced after the release audit: Railway still runs `2bd9c24` with Media disabled. Worker created the empty `media` logical database and restricted `yates_media` owner/login on existing Postgres, migrated the two link/PIN tables, and staged required Media/Tailscale variables without deployment. Worker local source merged current trunk, now `24edc29`, with Media28/28, gateway17/17, registry3/3 and Root16/16 locally passing; no exact-release CI or production playback established.

Management-credential handoff: coordinator stored only the native Carter Plex token in Personal 1Password `Carter Plex Management`, concealed ref `op://ic3xdwmtaekbrxummdmovsojwe/fc3nixlejbs35pkgpnzhkbjpkq/credential`, and independently verified private readback. Secret travelled only captured SSH/process memory and broker stdin; no plaintext file/argv/log/chat. **Plex grants owner scope to this credential**; gateway confinement to rescan/activity is application enforcement, not vendor token scoping. Worker owns staging `MEDIA__PLEX_MANAGEMENT_TOKEN` via stdin/skip-deploys and presence readback. No Carter settings, Plex identities, shares or tokens were created/changed. Real non-owner linking, native playback, sharing/revocation, public routing and final release gates remain pending.

Tailnet policy delta: replace the old default grant source `*` with `autogroup:member`, retain its destinations/ports, and add `tag:media-gateway` → `100.86.45.87` `tcp:32400`. Existing SSH rule is unchanged. The previous file had default allow-all, no tag owners, and no tests. Rollback is restoring that saved prior policy and revoking only the new enrollment key; preserve unrelated subsequent edits.

## Independent playback paths

**Observed:** Carter has IPv4/IPv6/UDP connectivity; NAT mapping is stable and NAT-PMP reports public IPv4. Serve/Funnel configurations are empty. A temporary direct-ingress mapping was created and removed as recorded below; Plex publishing, custom URLs and production DNS remain unchanged.

A coordinated upload-only Apple `networkQuality -d -M 15 -c` run completed successfully on Carter Wi-Fi (`en1`): reported upload throughput **154.18 Mbps**, base RTT **15.45 ms**, about299.6MB transferred in14.93seconds. This is a short WAN-capacity sample to Apple's NYC endpoint, not sustained Plex performance or a guarantee for every client path. It suggests headroom for two modeled8Mbps streams; Funnel/DERP limits, Wi-Fi variation, client bandwidth and higher-bitrate media still require measurement. The probe is finished.

| Candidate | Actual video path and documented properties | Experiment and remaining evidence |
| --- | --- | --- |
| Selected Railway baseline | Carter → private Tailscale path (direct or DERP, measure) → Railway → viewer. Railway remains in video path. | Worker delivery first. Test native discovery, sustained playback beyond edge request limits, seeking, two streams, authorization and revocation. |
| Supported Plex Remote Access | Carter → home router/public TCP ingress → viewer; truly direct when no Plex Relay is used. Exposes a narrow authenticated PMS port and home IP. | Temporary TCP32443 → Carter192.168.1.185:32400 passed external fresh-socket TLS/exact identity200 and catalog401; mapping removed. Plex Remote Access/manual-port setting was not changed. Native discovery/playback remains untested. |
| Tailscale Funnel | Carter → Tailscale Funnel relay → viewer. Relayed, not direct. TLS terminates at Carter's Tailscale daemon; relay cannot decrypt payload. Tailnet-domain names only, ports443/8443/10000, unspecified fixed bandwidth limits, beta. | Candidate isolated `carter.taile8fdd0.ts.net:8443`, initially an authenticated synthetic loopback service. No Plex credentials or media until real limited-viewer checks and coordination. CLI exists; actual port-forward support needs qualification because current docs differ on macOS variants. |
| Dedicated public ingress with outbound tunnel | Carter → private tunnel → independently hosted relay → viewer. Avoids Railway video egress but remains relayed. | FRP/Tailscale plus TLS reverse proxy are credible. Requires a public host, operating budget, updates and equivalent grant enforcement. No host purchased or second Railway service created. |
| Cloudflare public Tunnel | Carter → Cloudflare → viewer; relayed. | Ordinary public Tunnel/CDN is not assumed suitable: current Free/Pro/Business video restrictions apply. DNS-only can still name other playback paths. |

Direct/Funnel ingress cannot enforce Media grants by itself. Plex-side sharing must reflect revocation, and active-session/token behavior must be measured. A successful HTTP range or browser load does not establish native phone/TV compatibility.

Before each public change, record exact hostname/port, current values, authentication boundary, rollback, time window and success criteria. For direct tests restore Plex publishing/manual-port/custom-URL values and remove only the test router rule. For Funnel stop only the test8443 endpoint and restore only experiment policy additions. Preserve native startup, drive mounts, working routes and unrelated settings.

## Measurement and release gates

### Direct transport test preparation

Authorized isolated test: request a NAT-PMP **TCP** mapping from external port32443 to Carter192.168.1.185:32400 with a180-second lifetime. No general UPnP toggle, Plex publishing, Remote Access, Relay, custom URL or production DNS change. A fresh read-only NAT-PMP public-address request succeeded; Plex `allowedNetworks` remains empty and unauthenticated `/library/sections` returns401.

Authentication boundary is unchanged PMS token validation. Probe only valid TLS with the existing plex.direct certificate and rejection of missing/random tokens; do not send an owner credential or fetch catalog/media. An external probe from the existing Railway container is requested from its owner. Local public-address loopback is not off-LAN evidence.

Rollback: delete only the mapping created by this test using the exact returned internal/external ports and lifetime0; the180-second lease is a crash-safe fallback. Abort if the router assigns another external port or reports an error. Success requires normal TLS verification and unauthenticated denial from a genuinely external source; it does not establish native discovery, permitted playback, Media authorization handoff or revocation.

Initial attempt: the web-fetch tool rejected the diagnostic URL before yielding HTTP evidence; its mapping was explicitly deleted. Railway exec was unavailable because that account has no registered SSH key. No account key/service/CI job was added just for probing. These limitations were bypassed with isolated diagnostic clients, not by weakening authentication.

### Observed off-LAN direct-ingress result

Two uniquely named temporary Cloudflare Workers acted only as HTTP/TLS diagnostic clients from EWR/Newark. They used fixed destinations/paths, no media credentials, no catalog/media response forwarding, and no production DNS. Both Workers were deleted and list-absence verified; diagnostic browser tabs were closed, preserving the router tab. This was not a Cloudflare video relay.

- Public endpoint: `74-101-107-30.98710cb861544e1ca739671dd3853ef2.plex.direct:32443`; NAT-PMP acknowledged exact TCP32443→Carter32400 with180-second leases.
- Ordinary external fetch: missing-token catalog401 in369ms; deliberately invalid token401 in181ms. Normal TLS trust validation was enabled.
- Stronger control used `cloudflare:sockets` fresh TLS connections with HTTP/1.0 and `Connection: close`. Before mapping, both fixed paths timed out after5s. With mapping, `/identity` returned200 and the **exact Carter machine ID** in95ms; `/library/sections` returned401 in101ms. After deletion, both new sockets again timed out after5s. Final delayed response was read back; browser-navigation timeout itself was not used as evidence.
- Edge case: ordinary Worker fetch reused established connections and continued200/401 after NAT mapping removal. Connection reuse is the likely explanation, not proven attribution. Removing ingress is **not** a reliable active-session or user-revocation mechanism.
- No matching diagnostic nonce appeared in the bounded Plex-log sample; do not claim server-log correlation. Exact machine identity plus mapped/unmapped fresh-socket controls establish endpoint reachability more strongly than an anonymous status alone.
- Cleanup: all test mappings explicitly deleted (result0/lifetime0), final new public socket refused, both diagnostic Workers absent, test tabs closed. PMS remained PID539/run1, ready, settings_match=true. Remote Access, Relay, custom URLs, production DNS, tailnet policy, startup and mounts were unchanged.

**This proves public transport and unauthenticated denial only.** No permitted public media stream, sustained throughput, seeking, two streams, native-client discovery, account linkage or revocation was tested. The home-upload capacity sample is separate evidence. A valid viewer credential must never be replaced by the owner credential to fill this gap.


### Coordinated live PMS rescan

Worker agreed to a coordinator-owned Movies2 window and confirmed no conflicting live tests. Carter preflight showed no activity/scanner and both configured sections refreshing0. Exactly one local `POST /library/sections/2/refresh` with the native management credential returned200. Immediately observed section2 refreshing1 plus `library.update.section` activity; at+1s refreshing returned0 and `scannedAt` advanced1796001105→1796002701. Activity stayed empty through+10s. This is an observed scan cycle and timestamp advancement, not a full media-integrity audit. No TV1 mutation was issued.

Afterward ready=true, settings_match=true, Movies63/TV5 and the same PMS PID539/run1. Credential stayed in Carter's process and was not emitted. The window is released and worker notified. This validates the real PMS POST contract; **Media admin/user authorization and public rescan delivery remain unverified**. Management-credential handoff was subsequently verified and staged by the worker; see the preparation checkpoint above.

- Label evidence observed, inferred or untested. Compare off-LAN TLS, first byte, throughput, beginning/suffix ranges, seeking, sustained playback, one/two streams, native discovery and permission loss.
- Separate home-upload capacity from Wi-Fi/LAN, relay bandwidth and Railway egress. Private LAN tests cannot measure the WAN ceiling.
- At the currently documented Railway egress price $0.05/GB, a modeled8Mbps stream uses3.6GB/hour, about$0.18/hour egress; two streams about$0.36/hour. These are bitrate calculations, not observed billing or total compute cost.
- Need an explicitly identified, possession-verified standard Plex/Media test user. Requested from Taylor; do not guess Kate's account. Revocation tests briefly remove that user's access.
- Production-ready requires real hosts/TLS, authentication, grants/linkage, live Carter path, native-client playback/discovery, user/admin rescan boundary, and honest denial/revocation results. Keep limitations visible if unavailable.
- Next: verified non-owner identity and possession/link/share flow; actual Railway enrollment/release checks; route-correlated native/public playback and revocation; safe rescan credential handoff. Coordinator-owned Movies2 PMS rescan window agreed; record results below. Alternatives cannot delay or replace the baseline without Taylor's later decision.

Sources checked 2026-11-29: [Plex Remote Access](https://support.plex.tv/articles/200289506-remote-access/), [Plex network settings](https://support.plex.tv/articles/200430283-network/), [Funnel overview](https://tailscale.com/docs/features/tailscale-funnel), [Funnel CLI/macOS port support](https://tailscale.com/docs/reference/tailscale-cli/funnel), [Tailscale connection paths](https://tailscale.com/docs/reference/device-connectivity), [Railway limits](https://docs.railway.com/networking/public-networking/specs-and-limits), [Railway pricing](https://docs.railway.com/pricing/plans), [Cloudflare Tunnel routing/video policy](https://developers.cloudflare.com/tunnel/concepts/routing/), [FRP](https://github.com/fatedier/frp), [Cloudflare fresh TCP/TLS sockets](https://developers.cloudflare.com/workers/runtime-apis/tcp-sockets/).

## Owner Plex link continuation — 2026-11-30

Taylor explicitly approved Plex account linking. Worker read-only audit confirmed production remains exact `4f08ebde09636f8a0488c8ae8ad6efb0a0d14eae` and anonymous boundaries remain401. Coordinator found yesterday's strong PIN expired, restarted through the real Media UI, and reached Plex's existing account email/password form. No account link, share, grant or playback proof has yet been established.

The matching personal Plex login entry was verified through the required broker (metadata only emitted). A secret-safe broker-to-OS-clipboard/native-paste attempt failed because IAB uses a separate virtual clipboard; stopped before password transfer. The original text clipboard was restored; task-owned nonsecret transfer script removed. No password, token or item JSON was emitted or stored in source. Google sign-in UI did not open an account chooser in this browser. Do not substitute the management credential, move a secret through tool arguments, or use deprecated password/PIN API shortcuts; worker confirmed current official Plex flow uses browser PIN authentication.

Next actual action is existing-account Plex sign-in in the prepared integrated-browser tab6, then return control for stable identity/link/share readback and playback tests. This is authentication, not another request to approve the already authorized linking. No coordinator jobs/mutations remain running; Carter and production routes were not changed during this continuation.

## Linked owner and playback-path qualification — 2026-11-30

The worker took over the user-facing browser in its own chat after the coordinator pane proved chat-scoped. Taylor signed into Plex Web there. Worker fixed the stale pending-PIN UI with Restart Plex sign-in, deployed exact `8f293706832658a568c9a5860c00df900278a24d` (Railway86448efa-263f-428e-ae08-aa22aeccf8b7, trunk required46381956998), and completed a fresh supported same-account PIN under Taylor's existing approval. Worker observed Plex stable ID26974597 linked and both configured libraries confirmed; no management-token substitution. Public shared apps remained healthy and anonymous catalog/provider APIs denied401.

Worker's first Fantastic Mr. Fox465 playback reached Pause, but the client selected Carter's LAN plex.direct connection, with no public gateway media requests. This is **local playback only**, not Railway streaming proof. That test began before the coordinated monitor; worker stopped it. Coordinator's later read-only baseline found the tagged gateway online, inactive, Rx12884/Tx29788 and no current direct peer address. Do not infer an active DERP path from idle status or peer region.

Next isolated proof uses a disposable loopback redirect for a supported same-account PIN, holding the real user-issued account/Carter resource tokens only in process memory, then explicit public gateway metadata465 and safe returned Part610 range requests. Worker owns browser, source and HTTP probe; coordinator owns read-only Carter byte/log/session observation. No Carter settings change or public probe endpoint needed. Begin the90s observation window only after auth is prepared. This is distinct from actual native/off-LAN compatibility.

Potential discovery correction: native `customConnections` is empty. Official Plex Custom server access URLs supports reverse proxies, but warns that omitted ports inherit Remote Access's port. If advertised later, the exact candidate is **https://plex.yates.live:443**, preserving publishing, Relay, allowedNetworks and security. Verify authenticated gateway behavior before making that narrow production-discovery change; coordinator owns it and rollback. No customURL change has been made yet.

### Public authenticated metadata/range proof and proxy correction

Three bounded read-only windows observed the tagged Railway peer100.106.251.61 and only safe465/Part610 request classes. The first two attempts reached public metadata200 but local parsing failed; neither requested video. The changed-condition third probe compared default compression with identity encoding using the same real PIN-issued viewer token. Default metadata declared/received3846 bytes, no Content-Encoding, gzip body and JSON parse failure. Identity encoding declared/received11929 bytes and valid JSON with one Part610. Exact beginning0–4095 and seek1048576–1052671 ranges each returned206 with4096 bytes and matching Content-Range from explicit `https://plex.yates.live`; this cannot silently fall back to LAN.

Coordinator's third window1796028064–1796028170 correlated two gateway metadata465 requests, two gateway Part610 requests and Rx+26880/Tx+86224. A separate non-gateway metadata request was counted separately. Peer became active with a direct address during requests (then idle); do not infer sustained bandwidth/DERP performance. Final ready=true/settings_match=true, launchd service PID630/run1. Older PID539 observations were earlier launchd job observations, not necessarily the native PMS app PID; no process-stability conclusion across these sessions. All monitors exited; native settings unchanged.

The worker confirmed source forwarded Accept-Encoding and compressed bytes/length while dropping Content-Encoding. It added Content-Encoding/Vary forwarding with a meaningful gzip regression test; exact merged candidate `d5faf5f5d48bc9a9b5d8b67f30321a9b74a58099` is awaiting production readback/postfix validation. Probe processes exited and transient viewer tokens were discarded; no management-token substitution, secret persistence, media file output or new public endpoint. These checks prove live public viewer authorization and bounded video-byte routing, not decoded/sustained/native playback, two streams or revocation.

Coordinator prepared explicit opt-in `python3 ~/dotfiles/src/carter/plex.py gateway`: verifies public HTTPS anonymous JSON401 with no native credential/redirect, appends only explicit443 URL while retaining other customURLs, reads back persistence, and leaves router/RemoteAccess/Relay/grants unchanged. Seven focused native Plex tests pass, including fail-closed anonymous-success/redirect/HTML-denial cases and existing library protections. Ordinary setup preserves the opt-in advertisement; check reports its presence without claiming native discovery. This command is prepared **but has not yet been applied**; wait for corrected gateway live verification and worker no-conflict window. Rollback removes only exact `https://plex.yates.live:443` (preflight customConnections was empty).
