# Ghostty config

macOS setup installs the stable Ghostty Homebrew cask when the app is missing.
It links `~/.config/ghostty` (or `$XDG_CONFIG_HOME/ghostty`) to this directory.
Ghostty reads the repo's `config` through that link. The setup leaves any existing
app bundle at `/Applications/Ghostty.app` or `~/Applications/Ghostty.app` in place.

Run `./install.sh` here to check or install just the link. An existing directory
or link to a different source needs manual migration. Ghostty loads any config
under `~/Library/Application Support/com.mitchellh.ghostty/` after the linked
config, so the installer reports local files that could override repo settings.

Validate the loaded configuration without opening a terminal window:

```sh
/Applications/Ghostty.app/Contents/MacOS/ghostty +validate-config
```
