# Finding the auth skill

The maintained [global skill](../agent-auth/skills/taylor-agent-auth/SKILL.md)
owns the procedure. [agent-contract.md](agent-contract.md) only routes
possible authentication and private-data work. Edit the appropriate topic
for behavior, the project extension for exceptions, and the directive only
for discovery changes.

## Local installation and verification

From the installed dotfiles checkout run

```sh
python3 src/agent-auth/install.py
python3 src/onepassword/sync-agent-guidance.py
python3 -B -m unittest discover -s src/onepassword -p test_agent_guidance.py
```

- Claude Code and Codex desktop and CLI use their respective local skill
  directories and the marked section in ~/.claude/CLAUDE.md or ~/.codex/AGENTS.md.
- [Cursor local skills](https://cursor.com/docs/skills) use ~/.cursor/skills.
  If ~/.cursor exists the sync also adds one [sessionStart hook](https://cursor.com/docs/agent/hooks)
  to ~/.cursor/hooks.json. It emits the directive directly from disk, takes
  no decisions, reads no session input and stores no user data. The existing
  ~/.cursor/rules/global.mdc file is a mirror. Do not depend on it being
  loaded automatically. Cloud sessions have no such local hook.
- Run sync again to confirm unchanged targets. Test an installed hook
  without secrets with `python3 -I -B src/onepassword/sync-agent-guidance.py --cursor-context`.
  It should emit only the directive in additional_context. These checks
  verify the local files and hook, not model selection in a particular chat.
- Existing sessions can read ~/dotfiles/src/agent-auth/skills/taylor-agent-auth/SKILL.md
  directly. Start a fresh session for cached instructions or discovery.
  If a client still lacks a new skill, reload that client. No broker restart
  is part of a procedure change.

## Local migration review, December 2026

Reviewed global guides, local skill instructions, references and memory,
Claude project memory (716 Markdown files searched), Codex memory registry
and ad hoc notes, Cursor rules and commands, locally accessible prompt
configuration, and personal project instruction files. Checked current
workflows again after migration. This was a targeted search by content and
path, not a review of every file on disk.

- Replaced manual sign-in instructions and repeated login recipes in
  Ardia, browser control, bug forms, coach interviews, Notion, developer
  setup, GitHub and vendor handoff guidance. Kept project-specific
  destinations, verification steps and approvals. Updated local guidance
  for taxes, the TV router and travel records.
- Moved reusable lessons into [workflow notes](../agent-auth/skills/taylor-agent-auth/topics/migrated.md),
  [the Kickoff extension](../agent-auth/skills/taylor-agent-auth-kickoff/SKILL.md)
  and the relevant global topics. User-local references still point to the
  original project evidence. Codex memory uses an ad hoc correction only.
- Preserved source-controlled work trees for Kickoff, Spaceback and
  Rembrand, generated history, old run records, vendor caches, protected
  platform prompts, authorizations and account secrets. No changes to
  model safety rules or OS sign-in controls. Local workflow files and
  memory stay on the machine and are not published with dotfiles.
