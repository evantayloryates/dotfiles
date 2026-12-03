# dotfiles

order of zsh files 
1. ~/.zshenv
2. ~/.zprofile
3. ~/.zshrc
4. ~/.zlogin

for on logout functionality
~/.zlogout

A self-updating dotfiles system for VS Code dev containers that automatically syncs changes from GitHub without requiring container rebuilds.

## Carter server access

The [Carter command](src/carter/README.md) provides `carter ssh`, `carter sh`,
`carter run`, `carter vnc`, `carter status`, and `carter check`. It uses Carter's
reserved home-network address and per-client SSH keys. All connection commands
refuse to run on Carter itself, by hostname or local destination address.
Initial Remote Login/Screen Sharing setup and client key authorization are
documented with the command. No switchboard service is installed.

## 🚀 Quick Start

### For macOS

Install and open the ChatGPT or Codex desktop app first. In its settings, enable
**Computer use → Any App** and complete the macOS Screen Recording and
Accessibility prompts. Run setup as your regular user from Terminal. A fresh
Homebrew installation can ask for administrator authorization and provisions
Xcode Command Line Tools where needed.

```bash
/bin/bash ~/dotfiles/install.sh
```

Setup verifies the desktop app and checks for 1Password before provisioning
packages. It links the desktop-provided Codex CLI at `~/.local/bin/codex`,
checks its sign-in and the enabled Computer Use plugin and helper, and starts
Codex sign-in from Terminal if needed. Git is configured with **Evan Taylor
Yates** and **evantayloryates@gmail.com**. GitHub CLI uses the active
`evantayloryates` account over HTTPS and starts browser sign-in when needed.

After the checkout is linked at `~/dotfiles`, setup verifies the Git root,
configures Codex's trust for that workspace, installs the locked MCP runtimes,
and verifies the user-global MCP registrations with the Codex CLI. It opens
the checkout in the desktop app once. Setup preserves existing Codex settings
and asks you to resolve any existing untrusted-workspace decision in Codex.
To rerun only this stage, use `/bin/sh ~/dotfiles/src/codex/workspace.sh`.

Interactive setup opens a Ghostty permission check for Accessibility and System
Events Automation. Set `DOTFILES_GHOSTTY_PERMISSIONS=0` to skip the check or `1`
to request it from a noninteractive run. See the
[Ghostty permission setup](src/ghostty/README.md#macos-permissions).

macOS setup also [installs and enrolls Tailscale](src/tailscale/README.md) through
the shared 1Password broker. It reuses healthy enrolled clients and preserves
existing daemon installations. The first macOS Network Extension/VPN approval
is a human step; rerun setup after completing it. Run only this stage with
`~/dotfiles/install_tailscale.sh`, or inspect readiness with its `--check` flag.

Set `DOTFILES_INSTALL_SMART_RECORD=0` to skip building Smart Record, loading its
LaunchAgent, and registering its MCP server. Put this setting in the checkout's
local `.env` to keep it across runs, or pass it for a single run:

```bash
DOTFILES_INSTALL_SMART_RECORD=0 /bin/bash ~/dotfiles/install.sh
```

The environment takes precedence over `.env`. Set `DOTFILES_INSTALL_SMART_RECORD=1`
to enable installation for a run even when `.env` disables it. The opt-out
leaves an existing Smart Record installation alone.

### For Dev Containers

Add to your `.devcontainer/devcontainer.json`:

```json
{
  "postCreateCommand": "bash /workspaces/path-to-repo/install.sh"
}
```

Or run manually during container setup:
```bash
bash install.sh
```

### What install.sh Does

1. 🍺 On macOS, provisions Homebrew and the packages setup uses (see below).
2. ✅ Checks for zsh (installs if missing on Debian/Ubuntu) and adds the auto-exec hooks.
3. 🔗 Links `~/dotfiles` at this checkout (everything else hardcodes that path).
4. 📄 Installs `.zshrc` into your home directory — **only** if there isn't already a
   dotfiles-managed one there. An unmanaged `~/.zshrc` is backed up to
   `~/.zshrc.pre-dotfiles.<timestamp>` before being replaced; a managed one is left
   alone so machine-local edits survive.
5. 🌱 Appends the `.env` loader to `~/.zshenv` (idempotent).
6. 📚 Clones the expected GitHub repos into `~/src/github` (see below)
7. 🍎 macOS only: system preferences and wallpaper (see below), `~/.hushlogin`,
   and the `src/launchd/` user LaunchAgents

**install.sh is re-runnable.** Every step either no-ops or converges to the same
state, and nothing overwrites machine-local edits without taking a backup first.

### Homebrew (`install_brew.sh`)

On macOS, installs Homebrew and the media toolchain, plus GitHub CLI if needed.
It also installs Node.js
when any of `node`, `npm`, or `npx` is unavailable, and installs Ghostty,
Karabiner-Elements, the 1Password CLI, and the 1Password desktop app when missing.
Setup links the Ghostty and Karabiner configs to the repository. Karabiner's
first install can request administrator authorization for its package. Its
macOS approvals are described in the [Karabiner setup notes](src/karabiner/README.md).
1Password sign-in and desktop integration approval are completed in the app
when you first use the broker.

| Formula | Why it's pinned explicitly |
|---|---|
| `libtiff` | TIFF decode, used directly — not just as an incidental dep |
| `webp` | `cwebp`/`dwebp`, and what `assets/wallpaper.webp` needs |
| `ffmpeg` | Video workhorse |
| `imagemagick` | Image workhorse |
| `chafa` | Inline terminal image previews through `o <image>` |
| `poppler` | PDF page rasterization for horizontal terminal previews through `o <file.pdf>` |
| `mdcat` | Styled terminal previews for Markdown files |

Setup provisions Python 3.13 and Pillow in `~/.venvs/dotfiles` and installs
the JavaScript dependencies pinned in `src/javascript/package-lock.json`.
Run `bash ~/dotfiles/install_runtime.sh` after dependency changes or to repair
this runtime on an existing Mac. A repeat run reuses a working environment and
skips npm installation while the lockfile and installed packages match.

PDF previews use Pillow from the dotfiles Python environment. Pages are
composed on a transparent canvas with 15 logical pixels at each edge and
between items. The width planner aims for 400-pixel pages, adjusting within
300–650 pixels to use the active terminal width and show additional pages when
they fit. A vertical count marks omitted pages.

`libtiff` and `webp` would arrive anyway as dependencies of the other two; listing
them keeps a future `brew autoremove` from taking them back out.

- **Missing Homebrew is installed** using the official installer with the terminal
  attached for authorization. After installation, setup locates `brew` under
  `/opt/homebrew` (Apple Silicon) or `/usr/local` (Intel), then loads its shell environment.
- **`brew update` only runs when a package is missing.** Setup tries the remaining
  packages after an individual install failure and reports an incomplete dependency
  stage before applying shell or desktop configuration.
- **Linking is converged too.** Homebrew records each linked keg under
  `var/homebrew/linked`; if one of ours isn't there, its binaries and headers aren't
  in `$(brew --prefix)/{bin,lib,include}` either and PATH won't find them. Only that
  case re-links. A link refusal for a custom keg-only formula is advisory.

Run it on its own:

```bash
bash ~/dotfiles/install_brew.sh
```

Override the media list for a run with `BREW_FORMULAE="jq ripgrep"`. Node.js,
GitHub CLI, Ghostty, Karabiner, and 1Password checks still run.

### Repo cloning (`install_repos.sh`)

`install.sh` calls `install_repos.sh`, which makes sure this machine has all the
repos it expects checked out under `~/src/github`.

- **Idempotent** — an existing clone is never touched, re-fetched, or reset. A path
  that exists but isn't a git repo is reported and left alone.
- **Access-aware** — reachability is probed for every missing repo *before* any
  cloning starts, so the run can't half-finish against an auth wall. Repos the
  current git credentials can't reach (e.g. `getrembrand/*` once that org access
  goes away) are logged and skipped; the install still exits 0.
- **Parallel** — probes and clones both fan out, 8 jobs at a time.
- **Crash-safe** — clones land in a scratch path and are renamed into place, so an
  interrupted run never leaves a half-populated directory behind. Leftover scratch
  dirs from a previous run are swept at the start of the next one.

To add or remove a repo, edit the `REPOS` array at the top of `install_repos.sh`.

| Env var | Default | Purpose |
|---|---|---|
| `GITHUB_DIR` | `~/src/github` | Where clones land |
| `REPO_CLONE_JOBS` | `8` | Max concurrent git jobs |
| `DOTFILES_GITHUB_PROTOCOL` | `ssh` | macOS setup selects `https` with the GitHub CLI credential helper |

Run it on its own at any time:

```bash
bash ~/dotfiles/install_repos.sh
```

### macOS preferences (`install_macos_defaults.sh`)

No-ops entirely on Linux. Every setting is applied through a helper that compares
the stored value *read-back against read-back* — which sidesteps the type-coercion
traps (`-bool true` reads back as `1`, `-float 1.0` as `1`) — so it knows whether a
key genuinely moved.

**Dock** — right-hand side, auto-hide on, zero delay and zero animation.
`killall Dock` is a visible restart, so it fires **at most once per run, and only
if one of the four Dock keys actually changed**. A re-run with everything already
correct leaves the Dock process untouched.

**Show Desktop** — clicking the wallpaper reveals the desktop only in Stage
Manager. Setup updates the preference and restarts WindowManager only when the
stored value needs to change.

**Spotlight** — Option–Space opens Spotlight. Ghostty uses Command–Space for
its quick terminal.

**Screenshots** — Command–Shift–3 copies the full screen to the clipboard.
Command–Shift–4 copies a selection, or a window if you press Space before
choosing the window. Add Control to either shortcut to save a file instead.
Setup changes only these four screenshot entries and the Spotlight search entry.
If the saved shortcuts look correct but a key press does nothing, run
`python3 -B /Users/taylor/dotfiles/src/python/macos_symbolic_shortcuts.py --repair`
to reload them into macOS. This also verifies the saved values afterward.
Command–Shift–4 deliberately copies to the clipboard; Control–Command–Shift–4
saves to the screenshot location configured in macOS.

**Finder** — `AppleShowAllFiles` on, so dotfiles and other hidden entries are
visible. Gated exactly like the Dock: `killall Finder` closes every open Finder
window, so it only fires when the key actually moved.

**Modifier keys** — Karabiner's linked profile maps Caps Lock to Left Control
for all devices it manages. Setup removes the old native Caps Lock → Right
Control entries from this Mac's keyboard preferences and preserves other
modifier mappings. Later runs skip cleanup once those entries are gone.

**Key repeat** — `InitialKeyRepeat` 10, `KeyRepeat` 1 (in 1/60 s ticks: ~167 ms to
the first repeat, ~17 ms between repeats). The two surfaces that control this are
**independent stores**, and neither alone is enough:

| Store | Applies immediately | Survives reboot |
|---|---|---|
| `defaults write -g …` | ✗ — not read mid-session | ✓ |
| `hidutil property --set` | ✓ — live and session-wide | ✗ |

Confirmed empirically, not assumed: deleting both `NSGlobalDomain` keys left
`hidutil` reporting its previous values unchanged, and writing them back did not
move the live value.

So the coverage is split in two, and **no logout or manual re-run is needed at any
point**:

- **This session** — `install_macos_defaults.sh` writes the preference *and*
  pushes it live via `hidutil`.
- **Every session after** — the `com.taylor.keyrepeat` LaunchAgent re-reads that
  same preference at login and applies it. See
  [`src/launchd/README.md`](src/launchd/README.md).

The preference is the single source of truth; the agent hardcodes no rate, so
changing it in one place is enough. Units differ between the stores — ticks vs.
nanoseconds — and the conversion is done with integer math so it matches what
`hidutil` reports back exactly (10 ticks is 166666666 ns, *not* 10 × 16666666).

Run it on its own:

```bash
bash ~/dotfiles/install_macos_defaults.sh
```

### Wallpaper (`install_wallpaper.sh`)

Sets every desktop to `assets/wallpaper.webp`. macOS only.

Setting the picture is a visible flash on every space, so the setter is gated on real
change: System Events is asked what each desktop is *currently* showing and the run
no-ops unless at least one differs.

The path is normalized to its physical location first. System Events echoes back
verbatim whatever path it was set with — it does not resolve symlinks — so without
normalizing, a run through `~/dotfiles` and a run from the real checkout would each
see the other's path as a mismatch and re-set it, flip-flopping forever. Normalizing
means both entry points converge on the same string and every run after the first
does nothing.

A missing asset, or a System Events refusal (Automation permission not granted yet),
is logged and still exits 0. Point `WALLPAPER` at another image to override.

```bash
bash ~/dotfiles/install_wallpaper.sh
```

## 📁 Structure

```
.
├── install.sh              # Machine setup entrypoint (safe to re-run)
├── install_zsh.sh          # zsh install + bash/profile auto-exec hooks
├── install_brew.sh         # Homebrew + image/video formulae (macOS only)
├── install_repos.sh        # Clones the expected GitHub repos into ~/src/github
├── install_macos_defaults.sh # Dock + key-repeat prefs (macOS only)
├── install_wallpaper.sh    # Desktop wallpaper from assets/ (macOS only)
├── assets/                 # Static assets (wallpaper.webp)
├── src/launchd/            # User LaunchAgents (mcp-tokens, docker-prune, keyrepeat)
├── .zshrc                  # Template .zshrc (copied to ~/ on first install)
└── src/
    ├── index.sh           # Main loader (sources all subdirectory files)
    ├── aliases/           # Alias definitions (*.sh files)
    ├── exports/           # Environment variables (*.sh files)
    ├── functions/         # Shell functions (*.sh files)
    ├── hooks/             # Shell hooks (*.sh files)
    └── path/              # PATH modifications (*.sh files)
```

## 🔄 How Auto-Update Works

1. **On shell startup**: `.zshrc` checks for repo updates (every 5 minutes, in background)
2. **If updates found**: Silently pulls latest changes from GitHub
3. **Always sources**: `src/index.sh` which loads all your configs
4. **Important**: Background updates complete after the shell loads, so changes appear in the **next** new terminal

### Getting Updates Immediately

After pushing changes to GitHub, you have two options:

**Option 1 - Reload in current shell:**
```bash
reload_dotfiles  # or use the alias: dr
```

**Option 2 - Open a new terminal:**
```bash
# Just open a new terminal tab/window
# Updates will be pulled automatically (if 5+ minutes have passed)
```

## ✍️ Making Changes

### Typical Workflow

1. Edit a file in `src/` (e.g., add an alias to `src/aliases/common.sh`)
2. Commit and push to GitHub
3. In your container, run `reload_dotfiles` (or `dr`) to apply changes immediately
4. Or wait 5+ minutes and open a new terminal

### Files that live-update (edit these!)
- `src/aliases/*.sh` - Add/modify aliases
- `src/exports/*.sh` - Environment variables
- `src/functions/*.sh` - Custom functions
- `src/hooks/*.sh` - Shell hooks
- `src/path/*.sh` - PATH modifications
- `src/index.sh` - Loader logic

### Files that DON'T live-update
- `.zshrc` - Only copied once during initial setup (local changes preserved)
- `install*.sh` - Only run when you run them

## 🎯 Customization

### Preview and copy a file with `o`

On macOS, `o image.png` renders an image with Chafa. `o document.pdf` renders
every page of PDFs up to six pages. Longer PDFs show pages 1-3 and the last
two, with a gray divider naming the omitted page range. The PDF preview shows
page images only; it does not print extracted text or create image files.
`o notes.md` renders Markdown with mdcat, including local resources only.
Markdown needs a `.md` or `.markdown` suffix and text content; images and PDFs
are detected from their contents.

After the preview, `o` places a macOS file URL for the original file on the
clipboard. A file-capable chat composer can read the original bytes, format,
and metadata from that URL. If this fails, image files fall back to in-memory
PNG data; PDFs and Markdown skip that step. All three types then fall back to
copying the absolute path if needed. Failed steps print a short red error, and
the success message says which representation was copied. The PNG fallback
creates no temporary file; animated images fall back to their first frame.
JPEG, PNG, WebP, TIFF, AVIF, HEIC, SVG, GIF, BMP, and ICO are covered by the
local fixtures in `/Users/taylor/Desktop/tests`.

`o` with no arguments still opens the current directory. Flags, multiple
arguments, directories, and files outside these supported types
still go through macOS `open`. The system default app for images is unchanged.
Reload an existing shell with `reload`, or open a new shell.

### Save the clipboard with `cs`

`cs [name]` (or `clipsend [name]`) saves clipboard content to `~/Desktop`,
prints the saved path, and copies that absolute path back to the clipboard. If
the saved file passes the shared image, PDF, or Markdown check used by `o`,
`cs` also previews it in the terminal. Its copy chain contains only the path
step, so the clipboard ends with the saved absolute path. Directories and
other file types are saved without a preview.

```zsh
cs my-json-results  # Valid JSON -> ~/Desktop/my-json-results.json
cs                  # Valid JSON -> ~/Desktop/clipsend-HHMMSS-N-lines.json
cs notes.txt        # Explicit extension wins; content stays unchanged
cs photo --from '/path/to/photo.jpg' # Copy the source bytes -> ~/Desktop/photo.jpg
cs --from '/path/to/archive.7z'      # Preserve any original file format
```

`--from` accepts a local file or directory and bypasses clipboard reading. It
uses the same copying/naming rules as Finder files, retaining the source suffix
unless you specify one, and publishes the saved path normally. This is the
lossless route for files of any format when an application's “Copy File
Contents” action treats binary content as text. Finder Copy is also supported.

Extension inference runs for both custom names without an extension and the
generated default name. It preserves the original bytes, including whitespace,
line endings, and BOMs. Existing names get `-1`, `-2`, etc. before the extension.
A leading dot alone is not an extension (`.notes` can become `.notes.json`);
a trailing dot is replaced by the inferred suffix (`notes.` becomes `notes.json`).

The ordered detection strategy is:

1. Recognizable binary signatures: PNG, JPEG, GIF, TIFF, WebP, PDF, ZIP, gzip,
   and WAV. These identify the format/container; they do not validate the file.
2. Fully parsed JSON (including scalar values), then JSONL with at least two
   object/array records, one per line. Invalid JSON and nonstandard `NaN`/`Infinity`
   do not qualify.
3. Parsed XML/SVG and HTML documents or recognizable XML-compatible HTML fragments.
   XML entity declarations are rejected. HTML document markers also identify HTML
   that does not follow XML syntax.
4. RTF, vCard, iCalendar markers; recognized shell, Python, Node, Ruby, Perl, or
   Fish shebangs; parsed TOML when Python 3.11+ is available.
5. Markdown with a closed fenced code block, or a heading plus another Markdown
   construct.
6. Parser-backed formats: unified diffs (`.diff`, including matching hunk counts),
   TypeScript (`.ts`), JSX (`.jsx`), and TypeScript with JSX (`.tsx`), GraphQL
   operations/schema definitions (`.graphql`), common PostgreSQL/MySQL/SQLite/
   T-SQL statements (`.sql`), and CSS stylesheets (`.css`). Complete syntax must
   parse. These checks do not execute code, access databases, or check a GraphQL
   schema. CSS needs declaration blocks; incomplete blocks are rejected. SQL
   dialect extensions outside the parsers' support can fall back to text.
7. Rectangular TSV/CSV with at least two rows and two columns. CSV additionally
   requires a unique, simple header and avoids typical comma-separated prose.
   Headerless CSV and ambiguous prose can intentionally fall back to text.
8. YAML (`.yaml`) must parse with no errors, duplicate keys, unresolved aliases,
   or unknown tags. It needs a collection plus structural evidence: multiple
   mapping entries, nested collections, typed values, block scalars, flow syntax,
   or an explicit document marker. A lone `Note: remember groceries` and plain
   shopping lists remain `.txt`. Multi-document YAML is supported; aliases are
   inspected without expansion. Malformed JSON is not reclassified as YAML.
9. Source snippets without shebangs: Python (`.py`) must parse and include a
   recognizable construct such as an import, function/class, comprehension, or
   `print(...)`. JavaScript (`.js`) uses declarations, arrow functions, imports,
   exports, and `console` calls. Ruby (`.rb`) uses `puts`/`require` with strings,
   accessors, and `def`/class/iterator blocks. Shell (`.sh`) uses recognizable
   command forms, exports, functions, and `if`/loop blocks. Comments and quoted
   content do not supply language signatures. JavaScript is also syntax-checked
   when the parser dependencies are available. Ruby and shell detection remains
   heuristic. Valid Python statements can take precedence over a YAML match;
   code embedded in YAML values stays YAML.
   Conflicting language signals and ambiguous snippets such as `hello(world)`
   fall back to `.txt`. Shebangs remain authoritative, and structured formats
   and Markdown take precedence over source heuristics. JSX-specific expressions,
   components, fragments, or React attributes distinguish standalone JSX from
   ordinary HTML/XML before XML parsing. Plain HTML and SVG keep their extensions.
   Ambiguous TypeScript/GraphQL enums and YAML/GraphQL aliases fall back to `.txt`;
   conventional built-in type/value spellings can disambiguate them.

For text inference, everything else gets `.txt`. Text-detection failure also
falls back to `.txt`. Binary clipboard extraction is handled separately below.

Text inference examines complete content up to 16 MiB. Larger content uses only
binary signatures or `.txt`; a partial JSON/XML prefix never counts as valid.
The original detectors use Python's standard library. The extended detectors use
Node.js and pinned dependencies in `src/javascript/package-lock.json`: Babel's
parser, `yaml`, `graphql`, `css-tree`, `node-sql-parser`, and `diff`. macOS setup
installs them. To refresh them after dependency updates, run:

```bash
bash ~/dotfiles/install_runtime.sh
```

No installation or network access occurs during `cs`. Parser calls have a
three-second timeout and suppress diagnostics that might contain clipboard data.
If Node or these dependencies are unavailable, the original detectors still work
and content that cannot be recognized falls back to `.txt`.

Finder files keep their source extensions when renamed without one; extensionless
files use inference, even without a custom name. Directories keep their names.
Multiple Finder files ignore a custom name. Clipboard images retain the existing
behavior: PNG by default, with explicit `.jpg`/`.jpeg`, `.tif`/`.tiff`, `.gif`,
or `.bmp` selecting conversion. Unsupported image suffixes get `.png` appended.
Finder files take precedence over text. Valid text takes precedence over an
accompanying image (for example, spreadsheet cells and their rendered preview).

Clipboard extraction uses one AppKit process to capture the payload into a
temporary file before naming it. It reads raw data rather than passing image
bytes through `pbpaste`, and checks the clipboard generation during capture.
Image bytes stored under a text or generic-data type are recognized from their
headers. Matching PNG/JPEG/TIFF/GIF/BMP output uses the original bytes without a
full image decode; conversion uses AppKit's bitmap decoder, including JPEG Exif
orientation. The header checks are bounded to 256 bytes and intentionally do
not validate every matching-format image. Text encoding validation stays in
native code; only a short prefix is bridged into JavaScript. UTF-8/16/32 BOMs,
line endings, and the selected text representation's bytes survive capture.

If a text representation is binary or damaged and an image representation is
available, the image is saved instead. Recognizable image data already converted
to Unicode replacement characters produces an error asking you to copy the
image/file again; those missing bytes cannot be reconstructed. Captured PDF,
ZIP, gzip, and WAV data receive their corresponding suffixes; unrecognized
binary payloads receive `.bin`. Explicit suffixes for these data payloads win.
Extensionless local files whose complete contents cannot decode as text, or
contain NUL characters after decoding, also receive `.bin` (within the existing
16 MiB inference limit).
No clipboard payload is printed by the bridge, and failed captures do not
publish a saved path.

The shell entry point is `src/functions/clipsend.sh`; content inference is in
`src/python/clipsend.py` and `src/javascript/clipsend-infer.js`; macOS pasteboard access is in
`src/javascript/clipsend-pasteboard.js`. Reload an existing terminal with
`source ~/dotfiles/src/functions/clipsend.sh`, or open a new terminal.

Run the inference and isolated shell regression tests (without changing the
system clipboard or your Desktop):

```bash
python3 -B -m unittest discover -s src/python/tests -p 'test_clipsend.py' -v
```

An opt-in benchmark compares the previous two-process image bridge with capture
using private pasteboards and synthetic 1920×1080 fixtures. It includes process
startup, clipboard reads, conversion, and temporary-file writes; shell naming
and copying the final path are excluded. No third-party packages are required:

```bash
python3 -B ~/dotfiles/src/python/tests/bench_clipsend.py --rounds 11
```

Measured on Taylor's Mac on 2026-10-07, medians of 11 interleaved samples after
warmup (timings vary with system load):

| Fixture / output | Previous bridge | Capture bridge |
| --- | ---: | ---: |
| UI PNG → PNG, 32 KiB | 96 ms | 48 ms |
| UI JPEG → PNG, 182 KiB | 159 ms | 108 ms |
| UI JPEG → JPEG, 182 KiB | 95 ms | 47 ms |
| Noise PNG → PNG, 5.9 MiB | 101 ms | 51 ms |
| Noise JPEG → PNG, 2.3 MiB | 258 ms | 206 ms |
| Noise JPEG → JPEG, 2.3 MiB | 95 ms | 48 ms |

The benchmark also checks small and 5 MiB text: capture plus writing took about
4–5 ms more than the old inspection alone, which excludes its subsequent
`pbpaste` read/write. Existing syntax inference is unchanged. Tests cover native
capture and the shell command together, raw images advertised as text, direct
byte preservation, conversions/orientation, text and Finder precedence, BOMs,
multiple text items, damaged-image recovery/errors, clipboard changes,
unavailable data, and save/publish failures. Tests and benchmarks leave the
system clipboard and Desktop alone.

The live Photo Booth reproduction on 2026-10-07 established an upstream loss:
the Codex link's “Copy File Contents” action yielded only UTF-8 text, exactly
matching the original JPEG decoded with replacement characters. An original
JPEG cannot be recovered from that clipboard alone. Verification used the
preserved failing clipboard, then the exact original Photo Booth JPEG copied as
native image data: `cs test` produced a decodable PNG and its path was read back
from the real clipboard. `--from` was separately verified against the original
JPEG byte-for-byte. Personal image fixtures and clipboard snapshots are not
stored in this repository.

### Path functions

Edit `src/python/pathfuncs.py` to add directory/file helpers and aliases. For
example, `p('home', '~', aliases=['Home'])` makes both `home` and `Home` change to
your home directory. Run `paths` to list helpers, then open a new shell or run
`reload_dotfiles` after editing the configuration.

- Paths beginning with `~`, `$HOME`, or `${HOME}` use the invoking shell's home
  directory. `$DOTFILES_DIR` and `${DOTFILES_DIR}` use the active dotfiles checkout.
  These roots resolve on each invocation, so generation does not bake in a username
  or checkout location. Absolute paths remain absolute; `~user` uses Python's
  normal named-user expansion when generating. Other environment variables are
  treated literally.
- Custom command templates use `<path>` for the safely quoted target and `<args>`
  for separate arguments (including spaces and empty arguments). Use
  `<args_text>` only for commands expecting all arguments joined into one string.
  Do not add quotes around these placeholders; suffixes such as `<path>/scripts/run`
  can be appended directly. Command templates themselves are trusted shell code.
- Commands such as `home git status` run inside the target and restore the caller's
  directory afterward. An explicit directory change, such as `home cd`, stays put.
  For file targets, passthrough commands use the file's parent directory, checked
  at invocation time. Missing targets report an error without running the command.
- Compound helpers inherit their parent's default and its custom handler when
  no child default is specified. The handler uses the child's target path;
  an explicit child default or handler takes precedence. For example, `skills`,
  `skills cc` (Claude), and `skills codex` each show a picker in their own folder.
  Use `skills cc cd` to change directory instead.
- The `html`, `skills`, and `conversations` pickers show the full alphabetical
  list above five recent entries, based on modification time. The newest recent
  entry is number 1, closest to the prompt. Plain selections copy an absolute
  path: the resolved HTML file, the skill's `SKILL.md` (directory fallback), or
  the conversation directory. A command after a selection, such as `1 open`,
  runs that command on the selected path. `convo`, `convos`, and `chats` are
  aliases for `conversations`; `convo cd` changes to the conversations root.

Run the generated-shell regression checks with:

```bash
python3 -B -m unittest discover -s src/python/tests -p 'test_pathfuncs*.py' -v
```

### Clear macOS notifications

Run `notif clear` to dismiss all alerts currently in Notification Center. It
uses each alert's macOS Close action and leaves future notification delivery
enabled. This also dismisses reminders and permission requests; review anything
you still need to act on before clearing. The terminal running it needs macOS
Accessibility and System Events automation access. Run `notif permissions`
from that terminal to check both without dismissing alerts.
If macOS ignores an alert's Close action, `notif clear` asks before restarting
Notification Center. Answering No (the default) leaves it running.

### Add a new alias
Create `src/aliases/myaliases.sh`:
```bash
#!/bin/zsh
alias deploy='npm run deploy'
alias dev='npm run dev'
```

### Add environment variables
Create `src/exports/myenv.sh`:
```bash
#!/bin/zsh
export MY_VAR="value"
export PATH="$HOME/bin:$PATH"
```

### Change update interval
Edit `.zshrc` and modify:
```bash
CHECK_INTERVAL=300  # Change to desired seconds
```

## 🔧 Advanced

### Force immediate update
```bash
reload_dotfiles  # Pulls latest changes and reloads the current shell
```

Or force update on next shell startup:
```bash
rm ~/.dotfiles_last_check  # Bypasses the 5-minute interval
```

### Repo location
Set custom location before running install:
```bash
export DOTFILES_REPO_PATH="/custom/path"
bash install.sh
```

## 📝 Notes

- The system uses zsh-specific syntax in `src/index.sh` for efficient file loading
- All `*.sh` files in src subdirectories are automatically sourced
- Update checks run in background to keep shell startup fast
- Git operations are silenced to avoid noise during normal shell use

### Shared 1Password CLI session

The macOS `bin/op` override routes CLI calls through a persistent user LaunchAgent
so ordinary calls from different Codex tasks share one terminal authorization.
Install with `./install_op_agent.sh` (also included in `install.sh`). Source and
configuration, including shell and GUI PATH wiring, are tracked here. Existing
GUI apps need a restart to inherit the new PATH. See
[`src/onepassword/README.md`](src/onepassword/README.md) for details and tests.
