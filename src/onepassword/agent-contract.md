## 1Password — shared Claude and Codex broker

Both harnesses use `/Users/taylor/dotfiles/bin/op`, backed by the same
per-user 1Password CLI Broker. Read
`/Users/taylor/dotfiles/src/onepassword/README.md` for mechanisms and repair.

- If the task requires browser login, verify the site and account, then
  reuse the session or sign in with 1Password autofill without asking again.
  Unless Taylor or the task specifies otherwise, look for an unlocked
  extension in Chrome (primary profile), the integrated browser, then Ardia.
  Check each usual profile before switching, especially in Ardia. Briefly
  try other suitable browsers, then use the broker where supported. Ask
  only for a step that requires Taylor. Keep secrets out of chat and logs.
- For CLI or programmatic credential access use the absolute wrapper path,
  even if another connector is advertised. Do not call the Homebrew
  binary directly, create another terminal/tmux authorization session, change
  PATH to bypass the wrapper, or substitute a service account, SDK, native
  credential-request connector or cached token when the broker refuses.
- Establish account and vault before item access. Pass `--account` explicitly
  as a user id or email, never a server URL: `my.1password.com` now matches
  more than one account and `op` rejects it. Taylor's personal account is
  `7VFHSPIKIVERNPF7AU5VCUIJII` (evantayloryates@gmail.com); the work account
  is `YYCSREIJUREUJCH7KKCUZCGSZA` on `kudos-fit.1password.com`. Pass `--vault`
  for item commands, or use a verified `op://<vault>/<item>/<field>` reference.
  A work-named vault may live in the personal account: verify ownership rather
  than deriving the account from the item's name.
- A keepalive agent keeps the session authorized while 1Password is unlocked,
  so a Touch ID prompt during agent work is unexpected. If one appears, do not
  retry in a loop: run `op-audit status`, report it, and wait. Every broker
  request is audit-logged (caller process chain, cwd, sanitized arguments).
  Set `OP_BROKER_CALLER=<session or task name>` in the environment of your
  `op` calls so the log names you.
- Prefer short `op run` consumers and `op inject` with references. Capture
  `op read` privately only when a script must pass a value directly to its
  intended consumer. Do not print secrets, entire item JSON, environment dumps,
  resolved templates, or secret-bearing stderr into a chat or tool result.
  The wrapper preserves stdout; it does not redact secret output for you.
  Keep secrets out of command arguments, checked-in files and shell tracing.
- Long-running servers must not run inside `op run`: that monopolizes the
  serial broker queue. Resolve only their required fields with short captured
  calls, then launch the server outside the broker; do not persist plaintext.
- Exit 125 means broker unavailable and must fail closed. Report the repair
  hint and repair the shared broker only within authorized scope. Never fall
  back to the direct CLI. 1Password unlock, Touch ID and macOS approval
  belong to Taylor; do not approve those prompts for him or weaken permissions.
  `op whoami` alone is not proof of failure before an account is authorized.
- For smoke tests, use `--version`, sanitized broker status, scoped metadata
  calls, or the existing synthetic test suite. Verify the actual wrapper and
  broker process. Do not reveal a credential just to prove access. Item writes,
  copies, deletes, exports and credential changes need their own authorization.

- Automatic broker alerts start diagnosis and isolated candidate preparation
  immediately. Warranted changes must wait for the FIRST notification click:
  check `recovery.py --gate <episode>` for `releaseAuthorized:true` immediately
  before delivery. Before release, do not modify live-loaded source or install.
  After release, safely apply the verified fix or fully stage it for the next
  safe load without a second approval. Keepalive repeats the original alert
  hourly until clicked. Preserve active commands and broker PID/PTY/auth; human
  Touch ID/macOS consent remains required when the platform requests it.
- Generated `⚙️ fix-1p-broker/<date-time>` incidents must follow
  `/Users/taylor/dotfiles/src/onepassword/autofixes/AGENTS.md`: Eastern/DST naming,
  matching incident folder, sanitized artifacts, human/technical summary.html,
  compact summary.md, agent-doc updates, verified settlement, commit/push and
  native self-archive (or the scoped deferred native-API helper when desktop
  tools are absent). No-change conclusions may settle without a click; a fix
  awaiting its first release click is prepared, not settled. Do not archive
  unresolved work or the maintenance chat.
