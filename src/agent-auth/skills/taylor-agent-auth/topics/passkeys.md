# Passkeys and device approval

Check the service, account and browser profile. Reuse a signed-in session.
For an Apple Passwords or iCloud Keychain passkey, initiate the site's
normal passkey flow, select the matching entry where supported, then leave
any system verification to Taylor. Resume by checking the signed-in account
and requested workspace. Never request the Mac password in chat, simulate
Touch ID, change enrollment or approve a system prompt for Taylor.

For recurring work, prefer a provider-supported OAuth grant restricted to
the needed resources, or a scoped, revocable API token when authorized.
An existing grant can spare future prompts. Creating grants, registering a
new passkey or sharing credentials requires its own authority. An alternative
approved sign-in method is useful when offered by the site. A password
manager can store passkeys but cannot promise unattended device approval.

[Apple's Mac flow](https://support.apple.com/guide/passwords/mchl4af65d1a/mac)
and [Touch ID security](https://support.apple.com/105095).
