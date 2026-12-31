# Temporary files for protected input

Use autofill, a private pipe or a direct in-memory handoff first. When an
authorized consumer requires a filename, or a local diagnostic tool cannot
avoid logging a secret, use this fallback **before** invoking the producer.
Do not send a secret through agent messages, tool results, command arguments,
shell tracing, ordinary logs, crash reports or synced storage.

1. Use `/usr/bin/python3 -I /Users/taylor/dotfiles/src/onepassword/temporary_file.py`
   with `create`. Capture its single output path privately. It returns an empty
   mode 0600 file inside a random mode 0700 directory only after an independent
   launchd watcher has taken the directory lock. If creation fails, stop that
   handoff and use another supported route.
2. Run the same helper with `status PATH` and require `armed`. Pipe private
   producer output directly to `append PATH` on stdin, checking both exit
   codes. It never echoes the input. If a tool must write a log itself,
   require in-place writes to this exact file with no other copies, rotation,
   renaming or console echo. Send the path only to the intended consumer.
3. Close all handles, run `cleanup PATH` in a finally block even on failure
   and verify removal. Never print the contents to diagnose a failure. If
   cleanup fails, check whether the path already expired. Report any residue
   and handle actual exposure under [rotation](rotation.md).

The watcher removes the original file and its empty directory after **15
minutes since the last write**, then unregisters itself. Reads do not renew
it. The timer is a backstop, not permission to keep a copy. Sleep delays
cleanup until wake. Logout or reboot ends the transient job. The next
`create` or explicit `reap` cleans expired leases and rearms younger ones.
Replacements, symlinks, extra hard links and unrelated files are left alone.
This is local plaintext accessible to other processes running as Taylor.
Unlinking cannot erase open handles, snapshots or copies. If those limits
are unacceptable, keep the exchange in memory.

Test with synthetic data on macOS from `~/dotfiles/src/onepassword` using
`AUTH_LEASE_SMOKE=1 /usr/bin/python3 -B -m unittest -v test_temporary_file`.
