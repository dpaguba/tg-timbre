# Timbre

Telegram bot that turns voice messages into text. Send or forward it a voice message, a video note, an audio file or a video, or add it to a group and reply to a recording with `/text`. Speech is recognised by [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the machine the bot runs on, so the audio never goes to a speech service and no API key is needed.

**Try it: [@GetTimbreBot](https://t.me/GetTimbreBot)**

![Timbre](src/timbre/assets/cover.png)

## Settings

`/settings` opens a menu of buttons. Each private chat and each group has its own settings, and anyone in a group can change the group's. They stay with the group when Telegram turns it into a supergroup.

| Setting | Values | Default |
|---|---|---|
| Languages | any of 20 | none picked, detected automatically |
| Model | `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` | `small` |
| File format | TXT, Markdown, Word (DOCX) | Markdown |
| Timestamps | on, off | off |
| Mode (groups only) | on request, automatic | on request |

The transcript comes back as a reply to the recording. If it does not fit into one Telegram message, the bot sends it as a file in the chosen format. With timestamps on, each segment starts with its time.

## Private chats and groups

In a private chat every recording is transcribed. If something goes wrong, the bot says what.

In a group it:

- transcribes a recording when someone replies to it with `/text`
- in automatic mode, also transcribes every voice message and video note as it arrives (audio files and videos still need `/text`, since in groups they are mostly music and clips)
- writes no explanation when something fails: the recording gets 🤷, also when `/text` points at one over the limits
- in automatic mode, skips recordings over the limits without any reaction

Reactions show the state of a recording: 👀 it is waiting, ✍ it is being transcribed. The reaction is removed once the transcript is sent, and 🤷 stays if it failed.

Automatic mode needs the bot to see ordinary messages, so privacy mode has to be off: @BotFather → `/setprivacy` → Disable. Telegram applies the change when the bot joins a group, so remove it and add it again to groups it was already in.

## Run

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/). ffmpeg is not needed: PyAV reads the audio.

```bash
cp .env.example .env   # put the BotFather token into BOT_TOKEN
uv run timbre          # or: uv run python -m timbre
```

| Variable | Meaning | Default |
|---|---|---|
| `BOT_TOKEN` | token from @BotFather | required |
| `DATA_DIR` | folder for the database and temporary files | `data` |
| `MODEL_DIR` | folder for downloaded Whisper models | the default cache |
| `DEVICE` | `auto`, `cpu` or `cuda` | `auto` |
| `COMPUTE_TYPE` | CTranslate2 compute type | `int8` |
| `CPU_THREADS` | threads for transcription, `0` means faster-whisper uses 4 | `0` |
| `ALLOWED_MODELS` | comma-separated models offered in `/settings` | all of them |

A model is downloaded the first time a recording needs it, so that first answer takes longer.

On a 2-core VM set `CPU_THREADS=2`, or `1` when Lootly runs on the same machine.

## Tests and checks

```bash
uv run pytest
uv run pytest -m slow
uv run ruff check src tests
uv run ruff format --check src tests
```

The plain run uses fakes and downloads no model. The slow test synthesises a phrase with the macOS `say` command and transcribes it with `tiny` (about 75 MB on the first run). It is skipped where `say` does not exist.

`tests/test_style.py` fails on any comment or docstring in `src/` and `tests/`. Explanations belong in this README; the code says what it does through names.

## Layout

```
src/timbre/
  app.py            start-up: clean the work folder, connect, sync the profile, resume, poll
  config.py         Settings from environment variables
  profile.py        keeps the public name and descriptions in sync with texts.py
  texts.py          every user-facing text, English and Ukrainian
  storage.py        SQLite schema and queries, run in a thread
  chat/
    private.py      /start and recordings in private chats
    group.py        /text and automatic mode in groups
    settings.py     /settings and its buttons
    worker.py       the queue: download, transcribe, reply, one recording at a time
    incoming.py     reading a message: what media it holds, whether to refuse it
    outgoing.py     replies, files and reactions
    limits.py       length, file size and message size
  settings/         per-chat settings, their store and the keyboard
  jobs/             a queued recording and its store
  transcribe/       faster-whisper, languages and models, probing a file's length
  export/           message text and the TXT, Markdown and DOCX files
  assets/           avatar and the cover picture
```

`chat` uses the other packages and none of them imports it. Handlers get the worker, the settings store and the allowed models from the dispatcher, so tests pass in fakes.

## How the tricky parts work

**Languages.** With no language picked, Whisper detects one language for the recording. With exactly one picked, that language is forced. With two or more, multilingual decoding is on: the language is detected again for each window of audio, so a message that switches languages is written down in each of them. The selection does not limit detection to the picked languages.

**The 30 minute limit.** Telegram reports the length of voice messages, video notes, audio and video, so long ones are refused before anything is downloaded. A file sent as a document has no length, so the worker downloads it and reads the length with PyAV before transcribing.

**20 MB.** The cloud Bot API does not let bots download larger files. A file whose reported size is over the limit is refused right away, and a download that Telegram rejects as too big gets the same answer.

**Queue.** One recording is transcribed at a time and the rest wait. A job is written to SQLite when it is accepted and deleted after it has been answered or has failed, so after a restart the waiting recordings are picked up again. The job also counts how many times work on it has started. One that was started twice and never finished (it crashes the process, or two restarts in a row cut it off) is dropped at the next start: the recording gets 🤷, and a private chat is told that something broke. Each job keeps the settings it was accepted with. Asking again with `/text` for a recording that is still waiting or being transcribed does nothing. In a group, if the recording is deleted before its turn is over, nothing is posted: Telegram refuses the reply and the job is dropped. In a private chat the transcript is sent anyway. When Telegram's flood control asks to wait, the bot waits and sends the reply once more.

**Temporary files.** Each recording is downloaded into its own folder under `DATA_DIR/work`, which is deleted after the reply. A hard crash can leave such a folder behind with someone's audio in it, so the bot empties `work` on every start, before it connects to Telegram.

**Models.** Transcription runs in a worker thread, so the bot keeps answering while it works. The two most recently used models stay loaded, so chats with different settings do not reload a model on every message. `ALLOWED_MODELS` can hide the heavy ones on a small server; a chat that had picked a hidden model gets the first allowed one.

**Stopping.** A transcription that is already running in its thread cannot be interrupted, so the process may take a while to exit. The job stays in the queue and runs again on the next start, unless it has now been cut off twice.

**Plain text.** The bot sets no default parse mode: a transcript can contain `*`, `_` or `<`, and it is sent exactly as recognised.

**Lazy imports.** faster-whisper is imported when the first model is loaded and python-docx when the first Word file is written, so start-up and tests do not load them. This is why `transcribe/engine.py` and `export/files.py` are exempt from ruff's `PLC0415` (import outside top level). `texts.py` and `transcribe/languages.py` are exempt from `RUF001`, which flags Cyrillic letters that look like Latin ones.

**PyAV version.** PyAV is held below 19 in `pyproject.toml` because faster-whisper cannot decode audio with newer releases. `tests/test_dependencies.py` checks that decoding works.

**Data.** The database holds chat ids with their settings and the queue of unanswered jobs. Logs have chat ids, model, audio length, time spent and errors, never the text of a transcript.

**Profile.** The bot's public name and descriptions live in `texts.py`. On start the bot compares them with what Telegram has and sends only the ones that changed. The description picture cannot be set through this code: upload `assets/cover.png` by hand in @BotFather (Edit Bot → Edit Description Picture). The avatar is set there too: `/setuserpic`, then send `src/timbre/assets/avatar.png`.

## Limits

- Recordings over 30 minutes and files over 20 MB are refused.
- A queued or running transcription cannot be cancelled.
- Audio and video sent as documents are recognised by their MIME type, or by the file extension when the type is generic (`application/octet-stream`, `application/ogg`). If the length of such a file cannot be read, the 30 minute limit is not applied to it.
- In a message that mixes languages, a short Ukrainian fragment may come out as Russian.
- Speed depends on the machine and the model. Larger models are more accurate and slower.
- A recording that crashes the whole process (for example by running out of memory) is tried twice and then dropped.

## License

MIT. See [LICENSE](LICENSE).
