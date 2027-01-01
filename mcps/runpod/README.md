# runpod

Taylor's personal Runpod account, through Runpod's official
`@runpod/mcp-server`, pinned in `package.json` with its lockfile. The server
runs locally and signs in with an API key; there is no browser sign-in.

- Reached through anchor only (`runpod:<operation>`); not registered in any
  harness directly.
- The `runpod@runpod` Claude Code plugin is installed for its skills. Its own
  connection (hosted server, browser sign-in) is blocked by `deniedMcpServers`
  in `~/.claude/settings.json`, so there is one way in.
- Key: `RUNPOD_API_KEY` from dotfiles `.env`. The same key is in the 1Password
  entry "Runpod" (field `claude-mcp`), with how to rotate it.
- `POSTHOG_API_KEY` is blanked, so the package can never send its usage
  analytics with a key of ours.
- Install or upgrade: edit the version in `package.json`, run
  `npm install --ignore-scripts --no-audit --no-fund` here, run
  `node test/smoke.mjs`, then update anchor:
  `node ../anchor/src/import-service.mjs runpod --sensitive`, put back the
  trims listed below, and release with `../anchor/src/release.mjs`.
- On a fresh checkout: `npm ci --ignore-scripts --no-audit --no-fund` here.
- Run by hand: `mcps/_shared/bin/run runpod`.

Trims in anchor's `services/runpod/service.json`: no `organization` operations
(the key has no membership permission), the `keywords` used by discovery, and
`idempotency` "none" on everything that writes: Runpod does not dedupe on
anchor's keys, so anchor must never repeat such a call by itself.
It is marked sensitive because arguments and results can hold secrets.
