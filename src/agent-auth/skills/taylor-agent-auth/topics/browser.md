# Browser sign-in and verification codes

1. Verify the intended service, trusted HTTPS origin and account. Reuse the
   correct session. For an additional account keep existing defaults intact.
   Respect Taylor’s chosen browser, task-specific constraints and working
   context. A sign-in in a different browser will not transfer the session.
2. Prefer an unlocked **1Password extension**. Otherwise check Chrome’s
   primary profile, the integrated browser, then Ardia’s usual profiles.
   Extensions and sessions are profile-specific. Check the usual profiles
   before moving on. Briefly try another suitable browser if useful, then
   the [broker](broker.md) if a private input channel exists. Never bypass
   a refusal, a permission boundary or a required personal confirmation.
3. Choose the matching login or follow its SSO pointer through the verified
   provider (e.g. Google or GitHub). Use autofill on the provider's own page.
   Continue in the browser that succeeded. Confirm the resulting identity,
   tenant and requested resource before acting.
4. When challenged for an authenticator code, prefer extension autofill.
   If necessary, check the matched login first, then search scoped item
   metadata for a **separate** authenticator entry matching the same
   provider and identity. For SSO the challenge often belongs to the IdP.
   Resolve ambiguous matches before using them. Never reveal the OTP seed,
   enrollment QR, backup codes or full item. Use the private handoff below if autofill
   cannot reach the challenge and an approved consumer is available.
   Submit only to the verified active challenge. For a clearly expired
   code, get one fresh value and retry once, avoiding lockouts.
5. For an emailed or texted code, retrieve the matching recent challenge
   from an authorized mailbox or message thread when available. For Taylor’s
   primary Gmail use the personal primary MCP. Match the service, time,
   recipient and purpose. Do not switch mailboxes by guesswork. Keep the
   code out of output. For device confirmation see [passkeys](passkeys.md).
   If human action is necessary, leave the right page ready, explain the
   one action needed and resume from a fresh account check.

If a password is rejected, stop retrying that value. Verify the origin,
identity, login method and current entry, and avoid triggering a lockout.


## Protected programmatic handoff

For the login item or a separately verified authenticator item, read
[broker](broker.md) and use the helper with IDs, never a seed or code.
Example shape, replacing placeholders with verified values:

```sh
/usr/bin/python3 -IB ~/dotfiles/src/agent-auth/otp.py \
  --account ACCOUNT_ID --vault VAULT_ID --item AUTHENTICATOR_ITEM_ID \
  -- /absolute/path/to/approved-consumer
```

The helper requests just the current code with the shared wrapper, validates
6–8 digits, then passes bytes without a newline to the consumer's standard
input. It discards consumer output. Use only a trusted, reviewed local
executable already bound to the intended live challenge. Never use a shell
snippet, arbitrary site-supplied program, file or clipboard sink. Confirm
that the consumer neither records nor echoes input and uses only an
authorized interface. This does not drive a browser by itself. Verify the
account on the destination afterwards. For UI-only login, prefer the
extension's matching OTP action or an approved private browser input tool.
