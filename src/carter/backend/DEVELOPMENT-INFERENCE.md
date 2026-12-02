# Active development inference checkpoint

Taylor authorized image + prompt → text in Carter development only, provider
`codex_sub`, using Carter's existing logged-in subscription. Production declarations,
Plex, gallery data, credentials and production workers must remain unchanged.

Implementation ownership: generic expiring development API runner/control in
dotfiles; app-owned input validation/Codex adapter and benchmark/transcoding rig
in yates.live `apps/pics/carter/development/` and `apps/pics/scripts/`.

Carter CLI inspected live: `/Users/taylor/.local/bin/codex`, version
0.171.0-alpha.13.2, login status ChatGPT. Native model/list returned image-capable
Sol, Astra, Terra and Luna families with supported reasoning efforts. Default
starting point: gpt-6.2-sol, low reasoning. Do not inspect/export auth credentials.

Local source pipeline: iOS Photos aspect-fit request3000px, JPEG quality0.82;
server rotates and encodes WebP quality82 effort4. Rig must emulate both stages,
strip metadata and preserve source originals. Exact Photos/ImageIO parity is not
claimed for a Sharp-based emulation. User source `/Users/taylor/Desktop/images🌟/`.

Plan: bounded single POST endpoint, base64 image + text/provider, loopback Carter
access over existing guarded SSH, private local test artifacts, no public exposure.
New development sessions use the existing lifecycle/controller; fixed generic
runner, hot module reload, independent launchd job and bounded expiry. Image
processing is not enabled on the production stub contract.

Live 2026-12-01: development API PID29259, loopback POST `/v1/infer` through
`carter backend infer`. First real transcoded poster request returned200 and
structured text in6994ms end-to-end/6342ms provider. No credential export; native
Codex exec uses existing login, ephemeral sessions, read-only sandbox, ignored
personal config/instructions and disabled shell/web/agent tools. Three-model,
two-effort, three-input/two-repeat benchmark is in progress. Private images/results
stay in the yates worktree's ignored `.run/carter-inference/`; only safe counts/
timing evidence may be committed. Production A25101/C26867 and Plex630/caffeinate618
were independently unchanged after the host development extension install.

App changes stay on the development feature branch/PR; do not merge watched app
paths into master and accidentally trigger shared Railway production rollout.

## Final development checkpoint

- App source is published on `ety/carter-development-inference` in draft PR53,
  head01644461fb525fbd0dff6fdda71dbf96bb518304. Required CI46786432467 passed;
  Pics27, including7 Python provider tests, passes. iOS/shared runners skipped.
  No merge/shared Railway production release was performed.
- Dotfiles extension adds `dev-api`, `dev-api-status`, `dev-api-stop`, `infer` to
  the existing `carter backend` interface. Endpoint is POST `/v1/infer`, local
  bearer auth,12MiB wire/8MiB image limit, one active call,180s provider timeout.
  CLI bridges over guarded SSH; no public port or production credential is added.
- New host development tests5 pass locally and on Carter: independent launchd
  first start/adoption/restart, same-PID hot reload, last-good edit handling,
  expiry, auth, capacity/backpressure and credential rotation after explicit stop.
  Source/auth11 and existing production lifecycle16 regressions passed on Carter.
- Benchmark36/36 requests200 and valid JSON;3 images ×6 configurations ×2 repeats.
  All benchmark calls used one source revision f566c94b… and identical per-image
  bytes/prompt. Originals' hashes remained unchanged. Safe aggregate metrics are
  in `inference-benchmark-summary.json`; private inputs/raw outputs/comparison
  report remain in `/Users/taylor/src/github/yates.live-carter-v0/.run/carter-inference/benchmark/`.
- Median end-to-end seconds (low/high): Luna5.51/6.13, Sol6.42/6.76, Astra7.19/8.23.
  Small/easy samples, CLI startup and cache variation limit conclusions. Luna/low
  was concise and fast; Sol/low gave richer detail. No clear main-observation/OCR
  gain from high reasoning here; keep Sol/low default with explicit overrides.
- Final source12d3fb16… moves prompt stdin to a private request-scoped file so
  blocked pipe writes cannot escape the timeout. Hot reload preserved PID29259
  and a real image call passed afterward. Benchmark statistics refer to the fixed
  earlier source; the input/prompt contract did not change.
- Actual native inference cancellation returned499 `provider_cancelled`; no
  inference process remained. Restart loaded the latest generic harness with
  rotated dev credentials. Final development PID31419, local URL
  `http://127.0.0.1:58837/v1/infer`; ready source12d3fb16…; expires2026-12-01
  22:25:16 Eastern. Renew with `carter backend dev-api --app pics --source <app's
  development directory>`; add `--watch` for edits. No laptop watcher is required
  for the server to continue running until expiry.
- Final image call returned200 in6190ms, valid JSON. Idle live auth/provider/input/
  route checks returned401/400/400/404; while busy, invalid/new calls truthfully
  returned429. Native Plex630/run1, caffeinate618/run1 and production workers
  A25101/C26867 stayed unchanged. No production photo data or excluded media read.
- Task source stage and synthetic launchd jobs removed. The requested development
  API stays up with bounded expiry. Private scratch/report retained for Taylor.
  Codex authentication remains native; no tokens, passwords, images or prompts
  are checked in. Provider/session retention settings are not redefined by this rig.

## Batch/concurrency follow-up — active

Taylor selected GPT-6.2-Sol as the default (low reasoning retained), requested an
array of corresponding image/prompt inputs, and authorized parallel/bulk timing
experiments on development. Production remains excluded.

New contract: `{provider:codex_sub, items:[{id?,image:{media_type,base64},prompt}],
model?,reasoning_effort?}`. Ordered item results carry IDs/indexes/statuses/text;
whole-batch validation occurs before subscription work. Limits:16 items,8MiB
aggregate decoded images,12MiB wire,8000 output characters/item. Shared app pool
initially8 active native execs,32 outstanding jobs,30s queue deadline. Generic
runner supports a declared1–16 HTTP requests and defers reload until every active
request finishes. Independent provider limits are reported separately.

Carter has8GiB RAM/8 CPUs. The bounded load generator sends fixed inputs over one
SSH session and measures Carter-local HTTP (not repeated SSH handshakes), queue,
provider time, native process RSS and system swap. Planned ramp1/2/4/8/16 requests,
then4/8/16-image batches; stops increasing load on failure, provider rate limit or
1.5GiB measured native-exec memory budget. No blind quota retries.

Local app tests12, host development lifecycle6 and source/auth11 pass; latter two
also passed on Carter. Live three-item/different-prompt smoke returned ordered
Twitch/Brain/Discard in3464ms, default Sol/low. Development PID32017. Actual
throughput measurements and final chosen controls are pending.
