# Karabiner-Elements config

macOS setup links `~/.config/karabiner` to this directory before installing the
`karabiner-elements` Homebrew cask, so Karabiner starts with the repo config.
The signed package may request administrator authorization. Karabiner watches
the directory for changes, so the link points to the whole directory.
The active profile is in `karabiner.json`, and the reusable rule is in
`assets/complex_modifications/`. Karabiner's automatic backups remain local
and Git-ignored.

In Claude Desktop only, Cmd+Shift+O sends Cmd+N to open a new session instead
of Claude's Open Folder dialog. Other applications keep their own shortcut.

In Ardia only, Cmd+= sends Cmd+Shift+= so the unshifted key on the += key also
zooms in. Ardia already handles the shifted plus shortcut directly.

The default profile maps Caps Lock to Left Control for all managed keyboards.
Setup removes the old macOS Caps Lock → Right Control mapping so Karabiner
owns the remap. The profile has no mapping to Caps Lock.

Run `./install.sh` here to check or install just the link. An existing directory
or a link to a different source requires manual migration. If the Karabiner
user server is already loaded, the installer restarts it when creating the
link so it watches the repo path. Reruns with the correct link skip the restart.

Open Karabiner-Elements and follow its first-run prompts to enable remapping.
Keep its background items enabled, grant Accessibility, and allow the
Karabiner VirtualHIDDevice driver in **System Settings → General → Login Items
& Extensions → Driver Extensions**. Versions through 15.9 also require Input
Monitoring. `systemextensionsctl list` reports the driver as `[activated enabled]`
after approval. See the [required macOS settings](https://karabiner-elements.pqrs.org/docs/manual/misc/required-macos-settings/).
