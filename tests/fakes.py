from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from timbre.jobs.job import Job
from timbre.settings.model import ChatSettings
from timbre.transcribe.transcript import Segment, Transcript


class FakeBot:
    def __init__(
        self,
        media: bytes = b"audio",
        download_error: BaseException | None = None,
        reaction_error: Exception | None = None,
        send_error: Exception | None = None,
    ) -> None:
        self.media = media
        self.download_error = download_error
        self.reaction_error = reaction_error
        self.send_error = send_error
        self.downloads: list[tuple[str, Path]] = []
        self.reactions: list[tuple[int, int, str | None]] = []
        self.messages: list[dict] = []
        self.documents: list[dict] = []

    @property
    def emojis(self) -> list[str | None]:
        return [emoji for _, _, emoji in self.reactions]

    async def download(self, file_id, destination):
        self.downloads.append((file_id, Path(destination)))
        if self.download_error:
            raise self.download_error
        Path(destination).write_bytes(self.media)

    async def set_message_reaction(self, chat_id, message_id, reaction):
        self.reactions.append((chat_id, message_id, reaction[0].emoji if reaction else None))
        if self.reaction_error:
            raise self.reaction_error

    async def send_message(self, chat_id, text, reply_parameters=None):
        if self.send_error:
            raise self.send_error
        self.messages.append({"chat_id": chat_id, "text": text, "reply_parameters": reply_parameters})

    async def send_document(self, chat_id, document, caption=None, reply_parameters=None):
        if self.send_error:
            raise self.send_error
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

    def transcribe(self, path, model, languages):
        self.calls.append((path, model, languages))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make_job(**overrides) -> Job:
    fields = {
        "chat_id": 100,
        "message_id": 7,
        "file_id": "voice-file",
        "kind": "voice",
        "duration": 12,
        "private": True,
        "lang": "en",
        "recorded_at": datetime(2026, 12, 22, 13, 5, tzinfo=UTC),
        "settings": ChatSettings(),
    }
    return Job(**(fields | overrides))
