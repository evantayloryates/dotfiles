# Kickoff authentication memory

Keep dated, verified work-only exceptions here. No secrets, employee data,
client details, message contents or records from a restricted data source.
Record known consumers in 1Password following the parent rotation topic.

## developers@trainwithkickoff.com (verified 2026-12-30)

- 1Password: work account, Dev vault, item "Google" (developers@). Its password is stale: it now sits in the
  custom field "old password (do not autofill)" and the built-in password is empty, so autofill can't
  submit it. Tags `email-otp`, `sign-in-with-google`.
- Signing in to a site with developers@: use the site's emailed one-time code first; read the code in
  Chrome Gmail on the developers@ account (a secondary account in Taylor's primary Chrome profile, so
  use `authuser=developers@trainwithkickoff.com`). If the site insists on a password, use Sign in with
  Google with that Chrome account instead.
- Google itself (Cloud console, gcloud, admin) re-verifies developers@ with its password only; no
  "Try another way". Without a current password that step is Taylor's. Claude in Chrome's autofill
  can't see work-account items (it offers only taylor@'s "Google: Kickoff"), so a "wrong password"
  on developers@ means the wrong item was filled: stop, don't retry.
