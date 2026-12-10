# Changelog

## 2026-12-10.001

- Only clients are protected now. Answers can carry coach ids, names and
  per-coach rows in full, with no 11-floor for coaches.
- Answers can carry bare client, user, call and room ids with operational facts
  (status, versions, errors, event times). Ids never come back next to health,
  insurance or free-text content, or as a list chosen by a health value.

## 2026-12-09.001

- `zdr_ask` no longer fails with "did not respond to POST /session within 60s"
  when the harness is slow to wake. Starting a question (connection check, new
  session, sending the question) now shares a 4-minute window instead of 60
  seconds per request.
- A session the harness creates after its request timed out is found and used,
  not left behind empty. If the question still cannot be sent, that empty
  session is removed and the error says nothing ran and it is safe to ask again.
- `zdr_read` on an empty session says it never received a question, instead of
  calling it "not a de-identified zdr session".

## 2026-11-12.001

- Guide: how to get label counts over client texts. The harness now has
  `kickoffdb_query_export` (one SELECT straight to an export file, stats only),
  and its classifier reads `.jsonl` and `.json` exports; spilled tool output and
  work files are refused with the supported route named.

## 2026-11-10.001

- Guide: how to ask in parallel (at most 3 asks in flight per agent, about 8
  overall; one ask for several aggregates; bounded database questions). The
  harness's database tool now runs up to 4 queries at once instead of one.

## 2026-11-02.001

- `zdr_ask` no longer fails at 5 minutes. It sends the question with the
  harness's async endpoint and polls with short requests, so a long run cannot
  hit fetch's response-headers limit, which was being reported as "not
  reachable".
- After 9 minutes `zdr_ask` returns "Still running" with the `session_id`
  instead of an error. Collect the answer with `zdr_read`.
- `zdr_read` takes `wait_seconds` and reports `state`. It no longer passes
  narration from a running session off as the final answer.
- A follow-up on a busy session is refused rather than queued.

## 2026-10-18.002

- `zdr_read`: the question and final de-identified answer of a past session.
- `zdr_abort`: stop a busy session.
- `zdr_status`: server, connections, database tunnel and Terra archive health.
- `zdr_exports`: list exports with paths (never contents), archive, unarchive.
- `zdr_terra`: Terra archive status, or start a catch-up run.
- `zdr_sessions` now shows busy or idle and the owning agent.

## 2026-10-18.001

- Renamed from zdr-ask and moved into the MCP fleet. Tool names are unchanged
  (`zdr_ask`, `zdr_open`, `zdr_sessions`); the server is now registered as
  `zdr-agent`.
- Added `zdr_guide` and `zdr_whats_new`.
