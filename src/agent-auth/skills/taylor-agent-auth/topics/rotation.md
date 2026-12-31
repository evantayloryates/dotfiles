# Key usage and rotation

## Each time a consumer is verified

Taylor requests updating the matching 1Password item with **known usages**,
including Kickoff. Check the owner, vault, item, field, audience and actual
consumer first. Keep one line per location. Record configuration names,
service, environment and consumer only. Never paste a secret or customer
data into notes. Preserve existing notes. Check before adding duplicates.
Use the [broker](broker.md) through the local helper:

```sh
/Users/taylor/dotfiles/bin/agent-auth usage --account ACCOUNT_ID --vault VAULT_ID --item ITEM_ID --location 'Railway / app / production / API_KEY'
```

For Taylor's personal tokens, check variable names and deployment references
in `/Users/taylor/src/github/dotfiles/.env`, the relevant Railway project and
environment, GitHub Actions secrets (repo, org and environment), service
launchers and project-local config. Follow concrete evidence. Check consumers
of management keys separately. Never dump environment files or secret lists.
Kickoff credentials can be in a personal account. Keep ZDR, production and
work access boundaries. For an unsupported item, use an authorized
field-preserving editor or report the missing note without copying the item.

## Before declaring a key agent-rotatable

Restrict unattended replacement to Taylor's personal non-AWS keys. Never
auto-rotate Kickoff, other company, shared, AWS or ambiguous credentials.
Verify a real management API or browser path using a disposable least-privilege
key for that provider. Prove issuance, [private transfer](secure-handoff.md),
readback, a harmless authenticated request, consumer update and reload,
old-key revocation and rejection, and cleanup. Confirm a recovery route that
does not depend on the key being revoked. Record the method, owner, date,
known uses, validation and recovery steps on the item without values. Only
then record agent-rotatable status. Recheck on each run. A generic local
test or the existence of a Copy button is insufficient.

Prefer short-lived scoped credentials. Use a protected pipe or a
[pre-armed temporary file](temporary-files.md) when needed. Do not publish
a token or put it in chat, ordinary logs or source. Rotation cannot undo
access gained during exposure. When a task entails an unavoidable controlled
exposure of an eligible personal token, establish the full replacement path
first, minimize the exposure and complete rotation during the same task.

## Confirmed or high-confidence exposure

1. Immediately run `agent-auth mark --confirmed` with the three scoped ID
   flags above. This prepends a warning such as
   **🚨🚨🚨  Leaked Dec 1, 2026 at 5 PM EST  🚨🚨🚨**.
   Preserve all notes. Never mark a suspicion alone. If annotation fails,
   report it and continue containment. For work or AWS leave the warning
   and escalate to the owner for authorized remediation.
2. For an eligible personal token, use the verified issuer path to create
   a replacement, save it on the correct 1Password item and verify both
   readback and issuer identity/scopes. Revoke the old token promptly and
   confirm it no longer works. Prioritize containment even if an unknown
   consumer may break. If issuer access fails, retain the warning, report
   the exact outstanding step and continue independent remediation.
3. Only after those checks run `agent-auth resolve --personal-non-aws
   --revoked-and-verified` with the same IDs and field. This attests to
   external checks. The helper cannot revoke a provider key itself.
4. Update every known consumer privately, reload what needs it and test
   each real consumer. Include newly discovered uses and repair them with
   the current key. Never restore a compromised credential. Report
   issuer, vault, revocation and each deployment result separately.
