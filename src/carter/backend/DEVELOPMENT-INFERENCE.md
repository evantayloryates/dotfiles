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

## Batch follow-up final checkpoint

Implemented ordered image/prompt items and Sol6.2/low default. Final app revision
5fb72bee1563b18f93b747eaabeb43fc07dea246697dd1259c03b4c4b4190069.
The declared HTTP limit is16; app pool is8 native jobs,16 total outstanding,30s
queue deadline,180s provider deadline. Accepted batches return per-item status;
full admission returns429 without partial execution. Default output is bounded
to8000 characters/item. No blind retries. Structured CLI errors are classified
without returning raw messages, and rate limiting pauses queued work.

The initial16-connection burst failed before model work. Python3.9 defaults its
TCP backlog to5; generic development server now explicitly uses32. Synthetic
16-way launchd test passes locally/on Carter, as do all7 host lifecycle tests
and11 source/auth tests. Real16-connection invalid-provider burst changed from
6 expected400/10 resets to16 expected400; then16 real single-image calls passed.

Measured8-item runs at HTTP concurrency1/2/4/8 took49.5/24.4/12.4/7.7s, respectively
(0.16/0.33/0.65/1.04 images/sec).16 queued single-item requests took13.9s (1.15/s).
Single bulk4/8/16 took6.5/7.5/14.1s. At experimental32-outstanding, first two16-image
batches returned26/32 plus6 generic provider failures. A changed diagnostic run
returned32/32, but one item stretched the tail to143.1s. Cause of the first6 is
not established. More queueing did not provide dependable throughput. Reduced
final cap to16; two8-image requests then returned16/16 in14.0s total. Measured
peak native RSS1146.5MiB and system swap0. These are small fixed-input trials,
not a subscription maximum or latency guarantee. Recommend8-image batches.

Safe aggregate evidence: throughput-benchmark-summary.json; preserved private
failures/outputs and report.html under the app worktree .run/carter-throughput/.
Timings exclude SSH login/transcoding and reuse fixed derived bytes/prompt.
Three source originals retained exact hashes. App tests13 plus Pics27 pass.

Final development PID34507, local port59615, active/queued0; expiry 2026-12-01T22:54:06.719424-05:00.
Native Plex630/run1, caffeinate618/run1, prod A25101/C26867 remain unchanged.
Temporary source stages removed; no test jobs or inference work left. Requested
dev server stays running until expiry. Draft PR53 remains unmerged; no shared
Railway or production app release. Exact final PR CI recorded below after checks.

Final app head5dca70b7e562a056fd74c16672bc7738e2ac0e30 is pushed to draft PR53.
Exact-head CI46790996521 passed Pics and required; unrelated/shared/iOS jobs
skipped. Both repositories are published; app PR remains unmerged.

## Object localization experiment

Taylor authorized subscription-only object/coordinate experiments on development.
Existing dev session had expired, so renewed it with the same app revision
5fb72bee…; no generic host/runtime code or production contract changed.
27 native codex_sub image calls returned200 and strict detection JSON. Sol/low
matched-case median5.15s; Sol/high7.49s; Astra/low5.54s. Simple deterministic
shape/logo reference overlap averaged0.990, not general-photo accuracy. Eight
absent-target checks abstained. Crop refinement improved a tiny circle0.907→0.993
and small text0.755→0.900; an already-good cap board slightly worsened. Explicit
part semantics resolved a cap/tassel annotation ambiguity. One natural photo
only; no calibrated confidence, complete recall, segmentation or production claim.

App-owned prompt/parser/crop geometry helpers, fixture generator, experiment rig,
docs and sanitized metrics are in yates.live draft PR53, headbb48790. Private
images/raw answers/offline report are retained at
/Users/taylor/src/github/yates.live-carter-v0/.run/carter-localization/report.html.
Reusable instructions: apps/pics/carter/development/LOCALIZATION.md. Pics29 and
existing provider13 local checks pass. Report/real-photo overlays rendered and
visually inspected; source originals retain hashes. Exact-head CI recorded next.

Post-run development PID41534, local port61369, active/queued0, same app revision;
no native image inference process remains. Production serving/current bundle
and A25101/C26867 unchanged, native Plex630/run1 and caffeinate618/run1 unchanged.
No credentials exported, API keys used, external detector or adult media opened.
Temporary headless report-browser profile removed; no user browser touched.
Requested expiring development API remains running. No production merge/deploy.

Object experiment exact headbb4879039416a56f463f8ecf0c0ce9c343d92af8 passed
required CI46807701670 (Pics29, selected Taylor job; shared/iOS skipped).
Draft PR53 remains open/unmerged; private report retained; no pending work.

## Main-body boundary correction

Taylor confirmed the main cap body is the correct label extent. My earlier
explanation of the broad cap/tassel proposal was too generous; it is incorrect
for that contract. Preserve historical raw results, but use the accepted policy.

App-only helper update adds per-target definitions and a fresh visual verifier
with untrusted proposal overlay, accept/revise/abstain and consistent parsing.
Twelve native subscription calls on development:11 photo calls plus blank-image
control. Same label, explicit main-body/exclusions first pass0.950/0.964 overlap
versus original0.529. Reviewer corrected oversized/undersized proposals; initially
also revised a good one. Changed-condition two-normalized-unit tolerance then
preserved the good proposal exactly and still corrected bad ones. Blank proposal
control returned no object/abstain. Defined crop passes mapped back0.955/0.957.
No green/reference coordinates were supplied to inference. This is one-photo
regression evidence, not a correctness guarantee or calibrated acceptance score.
No automatic server verification orchestration or segmentation was implemented.

Draft PR53 app head23e5b17 includes helpers/tests/docs and sanitized evidence;
Pics30/provider13 pass locally. Private inspected report:
/Users/taylor/src/github/yates.live-carter-v0/.run/carter-boundary-review/report.html.
Earlier report's cap interpretation corrected; original numeric data retained.
Exact-head CI recorded below when done. No generic host or production code change.

Post-run dev PID41534 is idle at unchanged app revision5fb72bee…; production
A25101/C26867, Plex630/run1 and caffeinate618/run1 verified unchanged. Temporary
headless browser removed; private reports retained. Production/Plex untouched.

Boundary follow-up exact app head23e5b179d81e23f6d37a47f6941f5c13e32f7335
passed required CI46809150034 (Pics30 and selected Taylor job; shared/iOS skipped).
Draft PR53 stays unmerged. Reports/source published; no pending experiments.

## Separate full-human and face detection

Taylor requested full visible human subjects plus faces specifically. Added an
app-owned development prompt/parser profile: each subject has a per-image ID,
full visible person box, full/partial extent, and mandatory separate face entry.
Covered/out-of-frame/uncertain faces use null rather than an expected-head guess.
Strict geometry checks keep visible face boxes within their parent and reject
missing fields, extra attributes and duplicate IDs. No identity matching.

14 native Sol6.2/low subscription calls:8 initial cases,4 repeats,2 face-crop
candidates. All12 person-profile calls returned valid JSON and matched expected
subject/visible-face counts across2 natural photos and constructed crops,
opaque occlusion, repeated/mixed-scale depictions and a no-person background.
17 subject detections/13 visible faces across these12 calls; median provider5.23s.
Two crop candidates returned in3.43/2.98s, mapped through actual crop provenance,
retained original parent IDs and passed containment checks. No manual face-box
accuracy ground truth: repeated/crop overlap is consistency, not accuracy.

Source originals retain hashes; source HEIC decoded to task-owned PNG before the
normal JPEG82/WebP82 emulation. No exact Photos parity claim. Constructed repeated
photos are not a natural crowd or identity test. Portrait/face and multi-subject
examples were visually inspected. The renderer uses cyan person/orange face;
zoom candidates are separately marked. App docs PEOPLE-FACES.md and sanitized
people-faces-evidence.json record scope/limits. Pics33/provider13 local checks pass.
Draft PR53 app head62452f5; exact-head CI recorded below when finished.

Private annotated examples/report:
/Users/taylor/src/github/yates.live-carter-v0/.run/carter-people-faces/report.html.
No production automatic orchestration added; existing text API/runtime revision
5fb72bee… unchanged. Post-run dev PID41534 idle, no native image process remains.
Production serving/current/workers A25101/C26867 unchanged, Plex630/run1 and
caffeinate618/run1 independently unchanged. Temporary report browser and redundant
owned JPEG decode removed; requested dev server and private evidence retained.

People/faces exact app head62452f5 passed required CI46810988346 (Pics33,
selected Taylor job; shared/iOS skipped). Draft PR53 remains unmerged.
Report/examples retained; no pending work or user approval.

## Retain a general head region independently of visible face

Taylor clarified that partial occlusion/turn-away should retain a useful general
face/head region. The underlying photo had been in the prior face study; this
follow-up also used the exact attached cap-report screenshot. That screenshot
belongs to the earlier cap study, not the person/face report.

App development profile schema2 adds mandatory head visibility/box independently
of face visibility. Partial heads retain a supported approximate region; a face
may be null while its head remains. A truly out-of-crop/unsupported head is null.
Parser checks face inside head inside person. Historical schema1 reports require
explicit legacy reading; old report regeneration passed. Transport/runtime source
remain unchanged. Prompt-only client profile, no production orchestration added.

Eight native Sol6.2/low requests on6 cases plus2 repeats matched expected presence
counts (7 subject detections,6 head regions,3 visible-face regions). Exact user
screenshot and source photo returned head partial + face visible. Constructed
covered face retained head + face:null. Headless body returned both null; partial
hair/head crop retained head, background returned no subject. Natural full rear
view and calibrated head-box accuracy remain untested; covered-head bounds coarse.
Pics33/provider13 local checks pass. Draft PR53 app head625cd64, CI recorded below.

Private inspected head/face examples and report:
/Users/taylor/src/github/yates.live-carter-v0/.run/carter-head-regions/report.html.
Purple=head, orange=visible face, cyan=full subject. Screenshot cap annotation is
baked into the source, not generated head geometry. Source images unchanged.
Post-run dev PID41534 idle, unchanged runtime5fb72bee…; production serving/current
and A25101/C26867 unchanged, Plex630/run1 and caffeinate618/run1 unchanged.
Owned report-browser profile removed; requested dev API/private artifacts retained.

Head schema2 exact app head625cd6466f5f1055c69976698e490c28989dc00e passed
required CI46812018957 (Pics33, selected Taylor job; shared/iOS skipped).
Draft PR53 stays open/unmerged; source and reports saved, no pending experiments.

## Photo catalog first release and next experimental phase (2026-12-02)

App source PR53 is merged as17ed3e4a9251c3140dbc9a011057899480f78065; exact
required CI46826562793 passed. Railway5fc24727-bdba-4d34-a6af-6bfea36b843f
reports SUCCESS on that SHA. This release adds opt-in native iPhone OCR, typed
metadata/provenance, private lexical search and coarse diagnostics. It does not
activate Carter production inference or temporary original staging. New tables
from additive migration007 and search indexes were independently read back;
photo count unchanged. Build11 uploaded, processed and assigned only to the
existing internal TestFlight group. Paired inventory confirms live.yates.pics
build11 installed; its final UI smoke is still under investigation, not passed.

Physical Debug evidence:12 metadata/cloud-ID string round trips, eight EXIF
orientations, one real full-size native OCR→optimized-copy preparation, and
authenticated synthetic upload/restart/outbox/search/delete/consent restoration.
Seven local DB tests include withdrawal/re-opt-in epochs, ownership, deletion
tombstones and immutable acquisition context after rescans. PE plan/diff approved.
The personal PostHog project529521 is now yates.live; source package stamps
app_id/environment across PodSauce web/API/worker and isolated Pics diagnostics.
A persisted synthetic pics/dev event was verified; production event readback pending.

Carter dev module now uses fixed image-only catalog.py; no caller prompt. Source
36f1cd61e2aaf4462f1f0cb576b2eb9fbf8af8321758defef47380d3c1efd411
hot-reloaded successfully in PID41534. Production current/serving remains
daf7518445c0941a0ee5d1edeb685b8ebd4cacc03ad0214b7e49626b263068d6
(version0.2.1). Native Plex and original media were not modified.

Taylor authorized experimental personal/family Codex processing after the first
slice, with separate per-user consent and no paid API substitution. Next design:
apps/pics/docs/experimental-processing-v1.md in worktree yates.live-carter-v0,
branch ety/inframe-experimental-processing. It requires real schema2 ticket/worker
admission rather than mislabeling processing as a stub, direct encrypted private
UploadThing staging, attempt-scoped reservations/fences/cleanup and bounded
recognition. PE review is active; no generic host or production capability change
yet. User-facing release copy must omit backend implementation details; developer
docs retain them and privacy/consent retains truthful data-use facts.

Cleanup: private device reports and synthetic fixture receipts remain ignored
under .run/catalog-device and .run/catalog-release. No original Photos asset was
removed. The requested expiring Carter dev API and isolated laptop dev API remain
running; no raw credential was persisted in source. An interrupted UI-test attempt
was stopped before retrying after Taylor unlocked the phone.
