---
name: taylor-agent-auth-kickoff
description: Internal Kickoff overlay loaded by taylor-agent-auth for Kickoff work or credentials, including kudos-fit/kickoff.
user-invocable: false
---

# Kickoff authentication

Read [MEMORY.md](MEMORY.md). Apply the global workflow and Kickoff’s own
data-routing rules wherever the task runs. Company scope follows the
credential and consumer, including work credentials in a personal vault.

- Never automatically rotate Kickoff or AWS credentials. Keep a confirmed
  usage inventory on the correct 1Password entry, including service and
  configuration location without values, client details or private data.
  Follow the global incident guidance for confirmed exposure. Coordinate
  remediation with the responsible owner before changing a key.
- For new authorized Kickoff records, default to Taylor's personal 1Password
  account and its **Kickoff** vault unless the workflow gives a different
  destination. Developer environment handoffs use the work account’s
  **Database** vault. Verify ownership and permissions. Keep existing items
  in their current vaults.
- For Kickoff Notion, use work Google SSO and prefer the authenticator code
  on the matching Google entry. Verify the work identity and workspace.
- Respect production approvals, ZDR and database restrictions. A successful
  sign-in never expands a query, messaging or provisioning authorization.
- For an authorized integration credential, prefer reversible, least-privilege
  access and a short machine-specific title. Use native fields for username,
  credential, validity dates and hostname. Keep notes and known usages compact.
