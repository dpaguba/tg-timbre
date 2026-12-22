import io
import wave
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from timbre.chat.outgoing import DONE, FAILED, WAITING, WORKING
from timbre.jobs.job import Job
from timbre.settings.model import ChatSettings
from timbre.transcribe.transcript import Segment, Transcript


def silent_wav(seconds: int = 1, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(rate)
        recording.writeframes(bytes(2 * rate * seconds))
    return buffer.getvalue()


def every_reaction(error: Exception) -> dict[str, Exception]:
    return dict.fromkeys((WAITING, WORKING, DONE, FAILED), error)


class FakeBot:
    def __init__(
        self,
        media: bytes = silent_wav(),
        download_error: BaseException | None = None,
        reaction_errors: Mapping[str, Exception] | None = None,
        send_error: Exception | None = None,
        send_errors: Sequence[Exception] = (),
    ) -> None:
        self.media = media
        self.download_error = download_error
        self.reaction_errors = dict(reaction_errors or {})
        self.send_error = send_error
        self.send_errors = list(send_errors)
        self.downloads: list[tuple[str, Path, dict]] = []
        self.reactions: list[tuple[int, int, str | None]] = []
        self.messages: list[dict] = []
        self.documents: list[dict] = []

    @property
    def emojis(self) -> list[str | None]:
        return [emoji for _, _, emoji in self.reactions]

    async def download(self, file_id, destination, **options):
        self.downloads.append((file_id, Path(destination), options))
        if self.download_error:
            raise self.download_error
        Path(destination).write_bytes(self.media)

    async def set_message_reaction(self, chat_id, message_id, reaction):
        emoji = reaction[0].emoji if reaction else None
        self.reactions.append((chat_id, message_id, emoji))
        if emoji in self.reaction_errors:
            raise self.reaction_errors[emoji]

    def _fail_to_send(self):
        if self.send_errors:
            raise self.send_errors.pop(0)
        if self.send_error:
            raise self.send_error

    async def send_message(self, chat_id, text, reply_parameters=None):
        self._fail_to_send()
        self.messages.append({"chat_id": chat_id, "text": text, "reply_parameters": reply_parameters})

    async def send_document(self, chat_id, document, caption=None, reply_parameters=None):
        self._fail_to_send()
        self.documents.append(
            {
                "chat_id": chat_id,
                "name": Path(document.path).name,
                "content": Path(document.path).read_bytes(),
                "caption": caption,
                "reply_parameters": reply_parameters,
            }
        )


def make_transcript(*texts: str) -> Transcript:
    segments = tuple(Segment(float(index), float(index + 1), text) for index, text in enumerate(texts))
    return Transcript(segments=segments, language="en", duration=float(len(texts)))


class FakeEngine:
    def __init__(self, *outcomes: Transcript | BaseException) -> None:
        self.outcomes = list(outcomes) or [make_transcript("hello there")]
        self.calls: list[tuple[Path, str, Sequence[str]]] = []

    def transcribe(self, path, model, languages, max_seconds):
        self.calls.append((path, model, languages, max_seconds))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make_job(**overrides) -> Job:
    fields = {
        "chat_id": 100,
        "message_id": 7,
        "file_id": "voice-file",
        "duration": 12,
        "private": True,
        "lang": "en",
        "recorded_at": datetime(2026, 12, 22, 13, 5, tzinfo=UTC),
        "settings": ChatSettings(),
    }
    return Job(**(fields | overrides))


SENT_AT = datetime(2026, 12, 22, 13, 5, tzinfo=UTC)


def make_media(file_id: str = "voice-file", duration: int = 12, size: int = 1000) -> SimpleNamespace:
    return SimpleNamespace(file_id=file_id, duration=duration, file_size=size)


def make_document(
    mime_type: str | None, file_id: str = "doc-file", size: int = 1000, name: str | None = None
) -> SimpleNamespace:
    return SimpleNamespace(file_id=file_id, mime_type=mime_type, file_size=size, file_name=name)


class FakeMessage:
    def __init__(self, chat_type: str = "private", message_id: int = 7, **fields: Any) -> None:
        self.chat = SimpleNamespace(id=fields.pop("chat_id", 100), type=chat_type)
        self.message_id = message_id
        self.date = SENT_AT
        self.from_user = SimpleNamespace(language_code=fields.pop("language", "en"))
        self.voice = fields.pop("voice", None)
        self.video_note = fields.pop("video_note", None)
        self.audio = fields.pop("audio", None)
        self.video = fields.pop("video", None)
        self.document = fields.pop("document", None)
        self.animation = fields.pop("animation", None)
        self.migrate_to_chat_id = fields.pop("migrate_to_chat_id", None)
        self.reply_to_message = fields.pop("reply_to_message", None)
        self.forward_origin = fields.pop("forward_origin", None)
        assert not fields, f"unknown message fields: {sorted(fields)}"
        self.calls: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, name: str):
        if not name.startswith(("reply", "answer", "react")):
            raise AttributeError(name)

        async def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))

        return record

    def names(self) -> list[str]:
        return [name for name, _, _ in self.calls]

    def replies(self) -> list[str]:
        return [args[0] for name, args, _ in self.calls if name == "reply"]


class FakeWorker:
    def __init__(self) -> None:
        self.jobs: list[Job] = []

    async def submit(self, job: Job) -> None:
        self.jobs.append(job)
