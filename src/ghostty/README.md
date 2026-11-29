# Ghostty config

macOS setup installs the stable Ghostty Homebrew cask when the app is missing.
It links `~/.config/ghostty` (or `$XDG_CONFIG_HOME/ghostty`) to this directory.
Ghostty reads the repo's `config` through that link. The setup leaves any existing
app bundle at `/Applications/Ghostty.app` or `~/Applications/Ghostty.app` in place.

Setup assigns **Option–Space** to Spotlight before starting Ghostty. The linked
config binds **Command–Space** to Ghostty's global quick terminal. Setup starts
Ghostty in the background if needed and preserves existing terminal sessions.

Run `./install.sh` here to check or install just the link. An existing directory
or link to a different source needs manual migration. Ghostty loads any config
under `~/Library/Application Support/com.mitchellh.ghostty/` after the linked
config, so the installer reports local files that could override repo settings.

## macOS permissions

In **System Settings → Privacy & Security → Device Control and Data Access**
(**Accessibility** on earlier macOS), enable Ghostty for global shortcuts and UI
scripting. Ghostty requests this access when its config loads a global shortcut.
Interactive setup also starts a read-only check inside a dedicated Ghostty
window. Run `~/dotfiles/src/ghostty/install.sh --permissions` to open just the
check. Set `DOTFILES_GHOSTTY_PERMISSIONS=0` to skip it during setup or `1` to
request it from a noninteractive run.

If macOS asks whether Ghostty can control **System Events**, choose **Allow**.
The check reads Notification Center without dismissing alerts. If an existing
denial prevents the prompt from appearing, the check opens the relevant pane in
System Settings. Press Return in the check window after making the change. The
window closes when access is verified. macOS requires your approval for these
permissions even when an installer has administrator privileges.

The global quick-terminal shortcut and Notification Center access do not
require Full Disk Access. Review filesystem permissions separately if a command
run inside Ghostty needs access to a specific protected location.

Validate the loaded configuration without opening a terminal window:

```sh
/Applications/Ghostty.app/Contents/MacOS/ghostty +validate-config
```
