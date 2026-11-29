# Ghostty config

macOS setup installs the stable Ghostty Homebrew cask when the app is missing.
It links `~/.config/ghostty` (or `$XDG_CONFIG_HOME/ghostty`) to this directory.
Ghostty reads the repo's `config` through that link. The setup leaves any existing
app bundle at `/Applications/Ghostty.app` or `~/Applications/Ghostty.app` in place.

Run `./install.sh` here to check or install just the link. An existing directory
or link to a different source needs manual migration. Ghostty loads any config
under `~/Library/Application Support/com.mitchellh.ghostty/` after the linked
config, so the installer reports local files that could override repo settings.

## macOS permissions

In **System Settings → Privacy & Security → Device Control and Data Access**
(**Accessibility** on earlier macOS), enable Ghostty for global shortcuts and UI
scripting. Ghostty requests this access when its config loads a global shortcut.
Open Ghostty and that settings pane from setup with
`DOTFILES_GHOSTTY_PERMISSIONS=1 /bin/bash ~/dotfiles/install.sh`, or just open
the permission handoff with `~/dotfiles/src/ghostty/install.sh --permissions`.
macOS requires your approval in System Settings, including when an installer
has administrator privileges.

For `notif clear`, run `notif permissions` from a Ghostty shell. If macOS asks
whether Ghostty can control System Events, approve that specific request. The
check reads Notification Center without dismissing anything.

The global quick-terminal shortcut and Notification Center access do not
require Full Disk Access. Review filesystem permissions separately if a command
run inside Ghostty needs access to a specific protected location.

Validate the loaded configuration without opening a terminal window:

```sh
/Applications/Ghostty.app/Contents/MacOS/ghostty +validate-config
```
