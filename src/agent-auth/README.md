# Taylor agent authentication

Start at [the global skill](skills/taylor-agent-auth/SKILL.md). The
[installation and migration audit](../onepassword/auth-routing.md)
describes the short prompts. Both `~/dotfiles` and
`~/src/github/dotfiles` point at this checkout on Taylor's Mac.

## Existing sessions

The [Anchor module](../../mcps/anchor/services/agent-auth) is read-only.
An existing Anchor client can discover `agent-auth` and use
`agent-auth:read` with `{"topic":"start"}`. It reads the current file on
every request. Topic choices are in the service manifest. Use
`agent-auth:check` to check installation paths and broker liveness.
It does not prove authorization for a specific vault. Never put credentials,
item contents or personal data in MCP parameters. Use the broker locally.
There is no additional credential server to restart. For a cached skill
picker, read the file directly or use a new chat.

## Checks

From the dotfiles root on macOS:

```sh
/usr/bin/python3 -B -m unittest discover -s src/agent-auth
(cd src/onepassword && AUTH_LEASE_SMOKE=1 /usr/bin/python3 -B -m unittest test_agent_guidance test_temporary_file)
node --test mcps/anchor/services/agent-auth/service.test.mjs
```

The optional live test `/usr/bin/python3 -Bu src/agent-auth/smoke.py
--disposable-personal-vault VAULT_ID --browser` creates a real throwaway
API Credential, then archives it. Use only for authorized testing. It
prints the temporary loopback URL. Open it in Chrome, then press Return
in the test process. Wait for Armed before clicking Create and copy.
Do not copy anything else. This overwrites and clears the clipboard.
The local issuer checks the replacement and rejects the revoked token.
Omit `--browser` for private pipe testing. Check for a leftover test item
by the printed ID if interrupted. This test never enrolls a real provider
for unattended rotation.

## Verified on December 30, 2026

The existing Codex session discovered and called Anchor. Codex and Claude
Code CLI discovery returned the global skill. Cursor paths and hook output
were verified separately. Chrome issued a synthetic local token, the
Mac clipboard helper transferred it to a disposable Personal item through
the shared broker, and the local issuer accepted the saved token and
rejected its predecessor. Test items were archived. No live provider
credentials were rotated. An unrelated copy can terminate capture, so
have the page ready before arming the one-copy reader.
