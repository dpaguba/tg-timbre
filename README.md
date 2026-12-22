# Timbre

Telegram bot that turns voice messages into text. Send or forward it a voice message, a video note, an audio file or a video, or add it to a group and reply to a recording with `/text`. Speech is recognised by [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the machine the bot runs on, so the audio never goes to a speech service and no API key is needed.

It is the Telegram side of [Timbre](https://github.com/dpaguba/timbre), a desktop app that transcribes audio and video files on your own machine. The transcription engine, the language settings and the TXT, Markdown and DOCX files are ported from it.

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

The transcript comes back as a reply to the recording. If it does not fit into one Telegram message, the bot sends it as a file in the chosen format, named and dated by when the recording was sent (in UTC; for a forwarded recording, when it was first sent). With timestamps on, each segment starts with its time.

## Private chats and groups

In a private chat every recording is transcribed. If something goes wrong, the bot says what.

In a group it:

- transcribes a recording when someone replies to it with `/text`
- in automatic mode, also transcribes every voice message and video note as it arrives (audio files and videos still need `/text`, since in groups they are mostly music and clips)
- writes no explanation when something fails: the recording gets 🤷, also when `/text` points at one over the limits
- in automatic mode, skips recordings over the limits without any reaction

Reactions show the state of a recording: 👀 it is waiting, ✍ it is being transcribed, 👍 the transcript has been sent, 🤷 it failed.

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
| `COMPUTE_TYPE` | CTranslate2 compute type: `default`, `auto`, `int8`, `int8_float32`, `int8_float16`, `int8_bfloat16`, `int16`, `float16`, `bfloat16` or `float32` | `int8` |
| `CPU_THREADS` | threads for transcription, a whole number; `0` means faster-whisper uses 4 | `0` |
| `ALLOWED_MODELS` | comma-separated models offered in `/settings` | all of them |

A `DEVICE` or `COMPUTE_TYPE` outside these lists, or a `CPU_THREADS` that is not a whole number of 0 or more, stops the bot at start with a message that names the variable. Whether the machine supports the chosen compute type shows only when the first model loads.

A model is downloaded the first time a recording needs it, so that first answer takes longer.

On a 2-core VM set `CPU_THREADS=2`, or `1` when [Lootly](https://github.com/dpaguba/tg-lootly) runs on the same machine.

## Tests and checks

```bash
uv run pytest
uv run pytest -m slow
uv run ruff check src tests
uv run ruff format --check src tests
```

The plain run uses fakes and downloads no model. The slow test synthesises a phrase with the macOS `say` command and transcribes it with `tiny` (about 75 MB on the first run). It is skipped where `say` does not exist.

`tests/test_style.py` fails on any comment or docstring in `src/` and `tests/`. Explanations belong in this README; the code says what it does through names. `tests/test_layout.py` checks that only `app.py` imports `chat` and that the settings package does not load the file writers.

## Layout

```
src/timbre/
  app.py            start-up: clean the work folder, create the database, connect, sync the profile, resume, poll
  config.py         Config from environment variables, checked at start
  profile.py        keeps the public name and descriptions in sync with texts.py
  texts.py          every user-facing text, English and Ukrainian
  storage.py        SQLite schema, created once at start, and queries run in a thread
  chat/
    private.py      /start and recordings in private chats
    group.py        /text and automatic mode in groups
    settings.py     /settings and its buttons
    worker.py       the queue: accept, resume after a restart, count attempts, one recording at a time
    pipeline.py     one recording: download, measure, transcribe, reply; returns an outcome
    outcome.py      the four outcomes and the reaction and text each one gets
    incoming.py     reading a message: what media it holds, whether to refuse it, when it was recorded
    outgoing.py     reactions, and the reply as a message or a file
    limits.py       length, file size, message size and download time
  settings/         per-chat settings, their store and the keyboard
  jobs/             a queued recording and its store
  transcribe/       faster-whisper, languages and models, measuring a file's audio
  export/           message text, the list of file formats, and the TXT, Markdown and DOCX writers
  assets/           avatar and the cover picture
```

`chat` uses the other packages and none of them imports it. Handlers get the worker, the settings store and the allowed models from the dispatcher, so tests pass in fakes.

## How the tricky parts work

**Languages.** With no language picked, Whisper detects one language for the recording. With exactly one picked, that language is forced. With two or more, multilingual decoding is on, and it detects the language once per 30 second window. A longer recording can change language from one window to the next, but a short voice message is a single window, so one that switches languages usually comes out in one language. The selection does not limit detection to the picked languages.

**The 30 minute limit.** Telegram reports the length of voice messages, video notes, audio and video, so long ones are refused before anything is downloaded. That length comes from the sender's app, and a document has none, so after every download the pipeline reads the length of the first audio stream with PyAV and refuses a file over 30 minutes before transcribing it. When neither the container nor the stream states a length (a browser recording saved as WebM, for example), the end of the last packet counts as the length; the packets are read, not decoded. A header can still claim less than the file holds, so the engine checks once more: faster-whisper decodes the whole file before it returns the first segment and reports the real length, and a recording over 30 minutes is refused at that point, before any text is recognised. A file PyAV cannot open, or one with no audio stream (a screen recording with the microphone off), gets "I couldn't find any sound in this file."

**20 MB.** The cloud Bot API does not let bots download larger files. A file whose reported size is over the limit is refused right away, and a download that Telegram rejects as too big gets the same answer. aiogram gives a whole download 30 seconds by default, too little for 20 MB on a slow connection, so the bot allows 300 (`DOWNLOAD_TIMEOUT` in `chat/limits.py`).

**Queue.** `chat/worker.py` keeps the queue and `chat/pipeline.py` does the work on one recording. One recording is transcribed at a time and the rest wait in the order they arrived. A job is written to SQLite when it is accepted, put on the queue right after, and deleted when it is finished, so after a restart the waiting recordings are picked up again. The job also counts how many times work on it has started. One that was started twice and never finished (it crashes the process, or two restarts in a row cut it off) is dropped at the next start: the recording gets 🤷, and a private chat is told that something broke. Each job keeps the settings it was accepted with. Asking again with `/text` for a recording that is still waiting or being transcribed does nothing.

**Outcomes.** The pipeline turns a job into one of four outcomes: sent, refused with a reason, gone, or failed. One function in `chat/outcome.py` maps the outcome to what the chat sees: 👍 for sent; 🤷 for refused and failed, plus the reason as text in a private chat; nothing for gone. A job is gone when the ✍ reaction comes back forbidden (the bot was removed from the group or blocked), and then it is dropped before the download. It is also gone when a group recording is deleted before its reply, because Telegram refuses the reply. Both cases leave one line in the log. In a private chat the transcript is sent even if the recording was deleted. When Telegram's flood control asks to wait, the bot waits and sends the reply once more.

**Reactions.** A reaction that fails is logged and the job goes on, whatever aiogram raised (including an HTML error page from Telegram in place of JSON). The one exception is ✍ refused because the bot was removed from the chat or blocked: the job ends there, before the download. The job is on the queue even when its 👀 fails. The 👍 is set after the outcome is known, outside the code that turns errors into 🤷, so a failed 👍 cannot follow a delivered transcript with "Something broke".

**Temporary files.** Each recording is downloaded into its own folder under `DATA_DIR/work`, which is deleted after the reply. A hard crash can leave such a folder behind with someone's audio in it, so the bot empties `work` on every start, before it connects to Telegram.

**Models.** Transcription runs in a worker thread, so the bot keeps answering while it works. The two most recently used models stay loaded, so chats with different settings do not reload a model on every message. `ALLOWED_MODELS` can hide the heavy ones on a small server; a chat that had picked a hidden model gets the first allowed one.

**Stopping.** A transcription that is already running in its thread cannot be interrupted, so the process may take a while to exit. The job stays in the queue and runs again on the next start, unless it has now been cut off twice.

**Plain text.** The bot sets no default parse mode: a transcript can contain `*`, `_` or `<`, and it is sent exactly as recognised.

**Lazy imports.** faster-whisper is imported when the first model is loaded and python-docx when the first Word file is written, so start-up and tests do not load them. This is why `transcribe/engine.py` and `export/files.py` are exempt from ruff's `PLC0415` (import outside top level). `texts.py` and `transcribe/languages.py` are exempt from `RUF001`, which flags Cyrillic letters that look like Latin ones.

**PyAV version.** PyAV is held below 19 in `pyproject.toml` because faster-whisper cannot decode audio with newer releases. `tests/test_dependencies.py` checks that decoding works.

**Data.** The database holds chat ids with their settings and the queue of unanswered jobs. `app.py` creates the tables once at start (`storage.init`); after that a query only runs its statement. Logs have chat ids, model, audio length, time spent and errors, never the text of a transcript.

**Profile.** The bot's public name and descriptions live in `texts.py`. On start the bot compares them with what Telegram has and sends only the ones that changed. The description picture cannot be set through this code: upload `assets/cover.png` by hand in @BotFather (Edit Bot → Edit Description Picture). The avatar is set there too: `/setuserpic`, then send `src/timbre/assets/avatar.png`.

## Limits

- Recordings over 30 minutes and files over 20 MB are refused. The length is checked again on the downloaded file, so a wrong length from the sender's app does not let a long recording through.
- A file without a readable sound track is refused.
- One queue serves every chat and there is no limit per chat, so a chat that sends many long recordings delays everyone else's. The bot is meant for the owner and friends, but it is public: anyone can use it or add it to a group.
- A queued or running transcription cannot be cancelled.
- Audio and video sent as documents are recognised by their MIME type, or by the file extension when the type is generic (`application/octet-stream`, `application/ogg`).
- A voice message that switches languages usually comes out in one language, even with both picked, because the language is detected once per 30 seconds. Detection is not limited to the picked languages, so a short Ukrainian message may also come out as Russian.
- Speed depends on the machine and the model. Larger models are more accurate and slower.
- A recording that crashes the whole process (for example by running out of memory) is tried twice and then dropped.

## License

MIT. See [LICENSE](LICENSE).
