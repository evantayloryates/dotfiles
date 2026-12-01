# speak

Speaks text through Cartesia, streaming, with the audio starting as soon as
the first bytes arrive.

```bash
speak Build finished, three tests failed.
speak --init-alt "Same line, the other voice."
pbpaste | speak
speak -- --text that starts with a dash
speak --off
speak --on
speak --status
speak -s
speak --help
speak --profiles
```

Everything after the optional voice flag is sent as one literal string. With no
arguments at an interactive prompt, `speak` shows a colored usage guide with
its current on/off status at the top. `-h` and `--help` show the same guide;
`--status` and `-s` print only the status. `--profiles` lists the default voice
first, followed by the other profiles. With piped stdin and no text arguments,
`speak` reads stdin. Colors are omitted when output is redirected or `NO_COLOR`
is set.

`speak --off` silences future calls to `bin/speak` until `speak --on`. Both
commands work in shells that are already open, without reloading them. While
off, regular calls exit successfully without compiling, contacting Cartesia, or
playing audio. Audio that has already started keeps playing. The shared state
is the directory `~/.local/state/speak/off`.

## Voice profiles

`voices.json` maps a profile id to the Cartesia request body for that voice.
Each entry also has `id`, `name`, and `description` for `--profiles`; those
fields stay local and are not sent to Cartesia.
The flag is the id: `--init-alt` selects `profiles["init-alt"]`. With no flag,
the `default` id is used.

Each profile's Cartesia settings are sent to `POST /tts/bytes`, plus the
`transcript`; display metadata is excluded.
Any Cartesia setting can go in it (`model_id`, `voice`, `language`,
`generation_config.speed`, `.volume`, `.emotion`, `output_format`). Keys that
start with `_` are local to `speak` and are not sent. Edits take effect on the
next run; no rebuild.

| id | voice |
| - | - |
| `init-default` | Skylar, en-US female, fast and flat (`distant`, about 1.4x) |
| `init-alt` | Daniel, en-US male, Cartesia defaults |

### Speed

Cartesia's `generation_config.speed` (0.6 to 1.5) is guidance, not a
multiplier: 1.5 measured only about 10% faster. For a real change, set
`_playback_rate` in the profile. The player time-stretches by that factor with
pitch kept, and it multiplies with whatever Cartesia did. `init-default` uses
speed 1.5 and `_playback_rate` 1.25, about 1.4x overall.

## Setup

`CARTESIA_API_KEY` in `dotfiles/.env`: a standard key from
<https://play.cartesia.ai/keys>. The admin key (`CARTESIA_ADMIN_API_KEY`) is
rejected by generation routes.

`bin/speak` compiles `speak.swift` to `.build/speak` on first use and whenever
the source is newer.

## Why it is built this way

- **One native process.** No interpreter start-up and no pipe to a separate
  player: about 12 ms from exec to the first line of `main`.
- **Device first, in parallel.** Opening the output device costs about 100 ms
  when it is awake and up to 500 ms for idle AirPods. It starts on its own
  thread before the request is built, so it overlaps the network wait.
- **Bytes endpoint.** One POST whose body streams as audio is generated. The
  WebSocket only wins when a connection stays open across utterances, which a
  one-shot command cannot do.
- **Raw `pcm_s16le` at 24 kHz.** No container header to parse, no decoder, and
  no codec frame to wait for: the first bytes are playable samples. 24 kHz
  covers speech; 16-bit is half the bytes of float for the same audible result.
- **Length does not matter.** Audio plays while the rest is still being
  generated, so time to first sound is the same for a word or a page.

`SPEAK_TIMING=1 speak hello` prints where the time went. `SPEAK_URL` points the
request at another server (used for the local mock in testing).
