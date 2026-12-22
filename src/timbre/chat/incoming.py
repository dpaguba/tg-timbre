from dataclasses import dataclass

from aiogram import F
from aiogram.enums import ChatType
from aiogram.types import Message

from timbre.chat.limits import MAX_DURATION, MAX_FILE_BYTES
from timbre.jobs.job import Job, MediaKind
from timbre.settings.model import ChatSettings

IN_PRIVATE = F.chat.type == ChatType.PRIVATE
IN_GROUP = F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP})
TIMED_KINDS: tuple[MediaKind, ...] = ("voice", "video_note", "audio", "video")
DOCUMENT_MIME_PREFIXES = ("audio/", "video/")


@dataclass(frozen=True)
class Media:
    file_id: str
    kind: MediaKind
    duration: int | None
    size: int | None


def media_of(message: Message) -> Media | None:
    if message.animation:
        return None
    for kind in TIMED_KINDS:
        if attachment := getattr(message, kind):
            return Media(attachment.file_id, kind, attachment.duration, attachment.file_size)
    document = message.document
    if document and (document.mime_type or "").startswith(DOCUMENT_MIME_PREFIXES):
        return Media(document.file_id, "document", None, document.file_size)
    return None


def refusal(media: Media) -> str | None:
    if media.duration is not None and media.duration > MAX_DURATION:
        return "too_long"
    if media.size is not None and media.size > MAX_FILE_BYTES:
        return "too_big"
    return None


def language_of(message: Message) -> str | None:
    return message.from_user.language_code if message.from_user else None


def job_for(target: Message, media: Media, settings: ChatSettings, lang: str | None) -> Job:
    return Job(
        chat_id=target.chat.id,
        message_id=target.message_id,
        file_id=media.file_id,
        kind=media.kind,
        duration=media.duration,
        private=target.chat.type == ChatType.PRIVATE,
        lang=lang,
        recorded_at=target.date,
        settings=settings,
    )
