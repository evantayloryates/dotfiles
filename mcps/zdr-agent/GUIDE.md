# zdr-agent

Kickoff production data that may hold client information goes through this
service, never another tool: Amplitude, BugSnag, PostHog, CloudWatch Lambda
logs, the live production database, call transcripts, and the restricted Slack
channels (#rd-bugs-and-feature-requests, #bugsby-beta, Field Notes).

Asking
- `zdr_ask` runs your question inside the harness and returns only a
  de-identified answer. Include the project, date range and filters. Answers
  can take minutes. Planning a larger piece of work is also just a question.
- The run lives in the harness, not in your tool call. After 9 minutes `zdr_ask`
  returns "Still running" with the `session_id`. That is not a failure and the
  question must not be sent again: call `zdr_read` with `wait_seconds` to
  collect the answer. A follow-up on a busy session is refused for the same
  reason.
- After an idle stretch the harness can take a few minutes just to start a
  question while it pages back into memory; `zdr_ask` waits up to 4 minutes for
  that. If it still says "too slow to start the question", nothing ran: ask
  once more a minute later, and do not retry in a loop.
- Follow up in the same conversation with the `session_id` from the answer.
  Sessions started in the ZDR Harness app cannot be continued or read here.
- Answers can carry coach ids, names and per-coach rows, and bare client,
  user, call and room ids with operational facts (status, versions, errors,
  event times). Ask for them by name when you need them. Ids never come back
  next to health or insurance content, or as a list chosen by a health value:
  that comes back as a count.
- `format: "json"` returns `{answer, figures, filters, withheld}`.
- When an answer says a field was withheld, `zdr_open` shows the full session
  on Taylor's screen. Never try to get withheld data another way.

Asking in parallel
- Every session shares one harness and a pool of 4 production database
  connections, so parallel asks compete. Keep at most 3 asks in flight per
  agent, and about 8 across all agents at once.
- One ask that wants several aggregates over the same tables beats several asks:
  the harness reads the schema once and runs the queries back to back.
- Bound every database question: a date range, an indexed filter (ids,
  `created_at`, `scheduled_at`) and aggregates rather than rows. A statement
  stops at 30 s, and a full scan of a large table such as `meeting_room_logs`
  or `sms` usually hits that limit and gets retried narrower, which costs
  minutes.
- An answer that says the database is busy means the pool was full for 45 s.
  Wait a minute and ask again; do not fan out more asks.

Counting or labelling texts (messages, visit notes, survey answers, transcripts)
- Ask for label counts, and say "export with kickoffdb_query_export (or
  kickoffdb_transcript_export) and classify the file with the classifier". The
  harness writes the texts to an export file, classifies it there, and returns
  only counts. Give the labels, the date range and any split (lane, coach,
  month); one export per date range of up to 200,000 rows.
- Never ask the harness to read texts to you, and never open or list the
  exports folder yourself.

Sessions
- `zdr_sessions` lists recent sessions with busy or idle state.
- `zdr_read` returns a session's state, question and final answer only.
  `wait_seconds` (at most 540) waits for a running one to finish.
- `zdr_abort` stops a busy session.

Harness resources
- `zdr_status`: health of the server, its data connections, the database
  tunnel and the Terra archive.
- `zdr_exports`: list exports (paths, never contents), archive or unarchive
  them. Hand a file to Taylor as its path plus `open -R "<path>"`. Never open
  or read export files yourself. Deleting exports and releasing fixtures are
  Taylor's, through the `zdr-harness` CLI.
- `zdr_terra`: Terra archive status, or `start` a catch-up run (safe to
  repeat). Query archived data through `zdr_ask`.

Not available here, on purpose: the harness's memory store (it can hold client
detail; ask instead), raw tool output, and anything from the app's analyst
agent.
