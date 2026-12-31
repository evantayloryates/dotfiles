# Transfer an issued credential

Read [broker](broker.md) and [rotation](rotation.md). Match the issuer,
account, scopes and destination before issuance. For a new key create a
dedicated empty API Credential in the verified personal vault first, capture
its ID privately and confirm the concealed field. For replacement verify
the existing ID. Avoid concurrent edits. The local helper uses the absolute
broker wrapper with JSON on stdin, checks the version again before writing
and reads back the saved fields. This is not an atomic provider transaction.

Use `/Users/taylor/dotfiles/bin/agent-auth` with **one** of these commands:

```sh
# Private producer emits only the token on stdout. Check producer success before writing.
agent-auth pipe --personal-non-aws --account ACCOUNT_ID --vault VAULT_ID --item ITEM_ID --field credential --prefix PUBLIC_PREFIX --length N
# For the issuer's Copy button, start this before clicking.
agent-auth capture --personal-non-aws --account ACCOUNT_ID --vault VAULT_ID --item ITEM_ID --field credential --prefix PUBLIC_PREFIX --length N
```

Prefer an official management API. Capture the successful response privately
in a short local program, validate it, then pass the token as subprocess
input to `pipe`. Do not interpolate it into arguments. Use an exact known
length and only a public format prefix. The CLI accepts printable ASCII
tokens. It restricts replacement to dedicated personal API credentials.
For usage or incident notes it also accepts Password and Secure Note items
without attachments. **Never round-trip a Login through JSON.**
[1Password warns that JSON templates can overwrite passkeys](https://www.1password.dev/cli/reference/management-commands/item).

## Browser-only issuers

1. Test the route first with disposable data in the actual browser.
   A page can report Copied while writing only to an isolated browser
   clipboard. Chrome's browser Copy control reached the Mac pasteboard in
   the local smoke test. Other browsers and providers can behave differently.
2. Use capture only with a distinctive public prefix of at least three
   characters, exact length, no concurrent copies or clipboard-history
   exposure, and an issuer flow that keeps the value out of screenshots
   and agent-visible page output. Clipboard access is shared across apps.
   Prefer a direct pipe when possible. Open the page before arming. Wait for Armed, then use the site's
   own Copy button within 60 seconds. The helper checks freshness and shape
   and clears the matched copy. A mismatch stops capture without clearing. Clearing cannot recall copies elsewhere.
3. Require a verified vault readback, then test the credential at the
   issuer. Format alone cannot establish provenance. Do not distribute a
   token or retire its predecessor based only on a successful copy.
4. On failure check vault and issuer state first. If the key was lost,
   revoke the orphan by its issuer identifier before retrying. If the
   browser clipboard is isolated, try a supported Chrome route or provider
   API. Never read page internals or print the clipboard to recover it.
   Do not ask Taylor to copy it unless every permitted route is exhausted.
