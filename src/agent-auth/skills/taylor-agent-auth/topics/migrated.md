# Workflow notes

Use these as starting points. Verify the current site and account. Keep
project-specific exceptions in the matching local extension.

## AWS IAM

If autofill leaves the Account ID or alias blank, check the sign-in URL.
An account-specific URL may prefill the alias. In Chrome on 2026-10-06
the field name and ID were both `account`. A matching 1Password custom
field label filled all three inputs after an authorized rename. Confirm
presence without displaying values. Editing the item requires its own
authority. Never rotate an AWS key automatically.

## Provider sign-in

Use [browser guidance](browser.md) and inspect the intended login record
for SSO. An email address on its own does not identify a login provider.
For CBS Sports the Personal login historically used email and password.
Autofill may submit automatically. Check the page before clicking again.
Stop on a rejected password to avoid lockouts. Validate the selected
account and sign-in method before another attempt.

## Missing credentials and custom services

For a missing or rejected key, confirm the expected account, product and
scope. A management key may not serve ordinary requests. Check matching
1Password records, their usage notes and authorized service configuration
by variable name. Look for known consumers in dotfiles, project environment
files and deployment configuration. Keep values private. Do not borrow
another identity's key or cross personal and work boundaries. Verify with
a minimal read at the intended service. See [rotation](rotation.md).

Keep Taylor's own services portable. Use the shared broker or the approved
dotfiles or service environment file backed by 1Password. Report the missing
configuration if absent. Avoid implicit Keychain fallback, traces of secret
launchers and global exports of provider tokens. Native app sign-in,
existing Mac-only integrations and code signing have distinct requirements.
See [broker](broker.md) and [passkeys](passkeys.md).

## One-time reveals

Browser clipboard transport differs across profiles and sites. A success
toast is insufficient. Test private transfer with a harmless value before
issuing a key. See [secure handoff](secure-handoff.md). Work credentials
remain subject to their project approvals, destination and handling rules.

## Verification

After a credential change compare only the intended field privately and
check unrelated fields are preserved. Record the outcome without values.
Prefer the newest challenge message from an authorized source. Refresh
a stale thread before deciding a code is unavailable.
