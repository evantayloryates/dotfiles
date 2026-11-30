# Media launch and Carter playback experiments

Checkpoint: 2026-11-29. **Release in progress; production usability is not established.** The larger [supervisor and application bundles plan](supervisor-brief.md) remains deferred.

## Ownership and selected release

Taylor authorizes the first production path: viewers → `plex.yates.live` HTTPS → existing shared Railway gateway → server-side Tailscale → Carter Plex. `media.yates.live` is the human entry. One Media app/grant model; no client VPN and no second Railway service.

- Implementation worker: Codex chat `01a2293e-c9ad-7c50-b70a-a6a0ea9f77f9` (carter: yates.live), worktree `/Users/taylor/src/github/yates.live-media`. Owns yates.live source, exact-revision tests, Railway delivery, production Media/Plex DNS, and app-owned checkpoint `apps/media/README.md`.
- Coordinator: Codex chat `01a1178d-fc2e-78f0-b55a-3690b5706ed3`, dotfiles/Carter operations, tailnet policy, live-server verification, and independent experiments. Coordinate narrow windows before shared Plex settings or live rescans change.
- Product: exactly `user` and `admin`, plus existing Root override. Users read/stream all configured libraries; only admin/Root rescan allowlisted libraries. Verify Plex identity possession and stable linkage; reconcile real Plex shares with Media grants, including revocation. Never send owner credentials to viewers.

## Connection contract

- Carter Tailscale IP: `100.86.45.87`, MagicDNS `carter.taile8fdd0.ts.net`, TCP `32400` only.
- HTTPS SNI/Host: `192-168-1-185.98710cb861544e1ca739671dd3853ef2.plex.direct`. Normal trust-store validation passed over the tailnet IP, TLS 1.2.
- PMS machine ID: `ffee57b25e16d1755ffa883fccfcd9c6803d4a29`.
- Numeric library allowlist: Movies **2**, TV Shows **1**. Safe PG test: Fantastic Mr. Fox, rating key **465**. Adult-labeled material stays unindexed and outside tests.
- Railway interface agreed with worker: userspace tailscaled, loopback HTTP CONNECT proxy, TLS to Carter with the SNI above. Proposed variables: `TS_AUTHKEY`, `MEDIA__PLEX_UPSTREAM_URL`, `MEDIA__PLEX_TAILNET_IP`, `MEDIA__PLEX_LIBRARY_IDS`, `MEDIA__PLEX_MANAGEMENT_TOKEN`.
- Viewer requests use only that viewer's validated Carter resource token. Account tokens and server resource tokens are distinct; native token handling must be observed, not inferred.
- Management token remains server-side and confined to authorized rescan routes. No dedicated non-owner management credential exists yet; native owner credential must never substitute for viewer authorization.

## Implemented and verified state

| Area | Implemented or locally tested | Live verified | Pending |
| --- | --- | --- | --- |
| Carter baseline | Existing native Plex setup and launchd supervision | PMS 1.43.5.11079, same PID539/run1, expected drive mounted, Movies63/TV5, SSH/VNC work | Public playback and native discovery |
| Private transport | Prior 27 synthetic gateway checks passed | LAN HTTPS/Tailscale authorized byte ranges; unauthenticated catalog401; 8MiB plus four parallel1MiB reads passed | Shared Railway-to-Carter relay and sustained public playback |
| Tailnet policy | `tag:media-gateway` admin-owned; only Carter TCP32400; embedded allow/deny tests | Saved policy reloaded; tests accept32400, deny Carter22/5900/443 and another IP32400; existing user SSH/VNC preserved | Actual tagged workload allow/deny probes |
| Enrollment | Reusable ephemeral-node key generated with gateway tag, description `YatesMediaGateway` | Key expires **2027-02-27**; stored in Personal 1Password and independently verified against Taylor's supplied temporary value | Scoped gateway enrollment and actual allow/deny connectivity probes |
| yates.live | Worker implementing real account/resource-token, PIN link, transport and authorization adapters; local fixture baseline exists | No real Media production release verified | Real identity/grants, Plex share reconciliation, exact-head gates, deployment, permitted/denied/revoked clients |

Worker dependency handoff: clean local `ety/media-poc` at **be16ca2**, not pushed/deployed; Media28/28 and earlier gateway17/17 checks pass. The last recorded Docker image is from **40d8f83**, not this newer head; rebuild/check the eventual exact release revision. The source has PIN linking, current-grant checks, server-token fingerprints, CONNECT/TLS, constrained part/range/timeline routes and rescan. Native protocol behavior remains unobserved. Avoid repeating unchanged builds/tests while required live inputs are absent.

Plex's supported UI offers an operator-run share/removal fallback; automatic Plex share provisioning and revocation remain unimplemented. The fallback is a candidate for Taylor to evaluate, not an adopted replacement for the release requirements. For a Media-granted, PIN-verified non-owner, the operator would grant Carter Movies2/TV1 in Plex Web → Settings → Manage Library Access, have that user accept, and verify both IDs via the viewer's own Carter server token. Removal would require the same UI's actual share removal plus401/403 or absence of both IDs using that same viewer token, and observed native/off-LAN revocation timing. An invitation toast or `revocation_pending` cannot establish completion. The detailed procedure is app-owned in `apps/media/docs/connectivity.md`.

Enrollment-key expiry affects future enrollments even though tagged node-key expiry is disabled. Arrange renewal before that date; do not reuse the preexisting unrestricted personal key. No key/token values belong in this checkpoint, logs, Git or chat.

Credential handoff completed through the shared broker: Personal account `7VFHSPIKIVERNPF7AU5VCUIJII`, verified reference `op://ic3xdwmtaekbrxummdmovsojwe/6w4zjuhzkg5gepq5fs6qyzektm/credential` (`Tailscale Railway Media Gateway`). Taylor supplied it as `TEMP_TS_KEY` in his ignored local `.env`; source was left unchanged and he was told the entry can now be removed. Worker may resume scoped ephemeral-container enrollment and read-only Carter TLS/unauthenticated-denial/ACL probes. Verified viewer, sharing, native playback and revocation gates remain open.

Tailnet policy delta: replace the old default grant source `*` with `autogroup:member`, retain its destinations/ports, and add `tag:media-gateway` → `100.86.45.87` `tcp:32400`. Existing SSH rule is unchanged. The previous file had default allow-all, no tag owners, and no tests. Rollback is restoring that saved prior policy and revoking only the new enrollment key; preserve unrelated subsequent edits.

## Independent playback paths

**Observed:** Carter has IPv4/IPv6/UDP connectivity; NAT mapping is stable and NAT-PMP reports public IPv4. Serve/Funnel configurations are empty. A temporary direct-ingress mapping was created and removed as recorded below; Plex publishing, custom URLs and production DNS remain unchanged.

A coordinated upload-only Apple `networkQuality -d -M 15 -c` run completed successfully on Carter Wi-Fi (`en1`): reported upload throughput **154.18 Mbps**, base RTT **15.45 ms**, about299.6MB transferred in14.93seconds. This is a short WAN-capacity sample to Apple's NYC endpoint, not sustained Plex performance or a guarantee for every client path. It suggests headroom for two modeled8Mbps streams; Funnel/DERP limits, Wi-Fi variation, client bandwidth and higher-bitrate media still require measurement. The probe is finished.

| Candidate | Actual video path and documented properties | Experiment and remaining evidence |
| --- | --- | --- |
| Selected Railway baseline | Carter → private Tailscale path (direct or DERP, measure) → Railway → viewer. Railway remains in video path. | Worker delivery first. Test native discovery, sustained playback beyond edge request limits, seeking, two streams, authorization and revocation. |
| Supported Plex Remote Access | Carter → home router/public TCP ingress → viewer; truly direct when no Plex Relay is used. Exposes a narrow authenticated PMS port and home IP. | Candidate temporary external TCP32443 → Carter192.168.1.185:32400, manual Plex public-port setting. Separate window/account, TLS and off-LAN proof required; not applied. |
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

Attempt outcome: NAT-PMP acknowledged TCP32443→32400 with lifetime180; the external web-fetch tool rejected the URL as an invalid reference before yielding any HTTP evidence. A `finally` cleanup immediately deleted the test mapping, acknowledged result0/lifetime0. The public-IP plex.direct hostname resolved correctly and its certificate validated over a private Carter socket before the mapping, but **public reachability/TLS remain unproven**. The existing Railway container had no registered SSH key, so its owner could not run an external exec probe; no new account key or service was added. Cloudflare account/subdomain metadata was read while evaluating another isolated probe mechanism; no diagnostic Worker was created. The enrollment-key dialog remains intact in the integrated browser's separate Keys–Tailscale tab; the Personal vault item is still absent.

- Label evidence observed, inferred or untested. Compare off-LAN TLS, first byte, throughput, beginning/suffix ranges, seeking, sustained playback, one/two streams, native discovery and permission loss.
- Separate home-upload capacity from Wi-Fi/LAN, relay bandwidth and Railway egress. Private LAN tests cannot measure the WAN ceiling.
- At the currently documented Railway egress price $0.05/GB, a modeled8Mbps stream uses3.6GB/hour, about$0.18/hour egress; two streams about$0.36/hour. These are bitrate calculations, not observed billing or total compute cost.
- Need an explicitly identified, possession-verified standard Plex/Media test user. Requested from Taylor; do not guess Kate's account. Revocation tests briefly remove that user's access.
- Production-ready requires real hosts/TLS, authentication, grants/linkage, live Carter path, native-client playback/discovery, user/admin rescan boundary, and honest denial/revocation results. Keep limitations visible if unavailable.
- Next: finish credential handoff and scoped Railway enrollment, get worker's exact tested revision/window, supply private rescan credential safely, and run coordinated production tests. Alternatives cannot delay or replace the baseline without Taylor's later decision.

Sources checked 2026-11-29: [Plex Remote Access](https://support.plex.tv/articles/200289506-remote-access/), [Plex network settings](https://support.plex.tv/articles/200430283-network/), [Funnel overview](https://tailscale.com/docs/features/tailscale-funnel), [Funnel CLI/macOS port support](https://tailscale.com/docs/reference/tailscale-cli/funnel), [Tailscale connection paths](https://tailscale.com/docs/reference/device-connectivity), [Railway limits](https://docs.railway.com/networking/public-networking/specs-and-limits), [Railway pricing](https://docs.railway.com/pricing/plans), [Cloudflare Tunnel routing/video policy](https://developers.cloudflare.com/tunnel/concepts/routing/), [FRP](https://github.com/fatedier/frp).
