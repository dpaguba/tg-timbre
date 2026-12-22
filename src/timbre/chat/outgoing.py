import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import AiogramError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import FSInputFile, ReactionTypeEmoji, ReplyParameters

from timbre.chat.limits import MAX_MESSAGE
from timbre.export.files import write_file
from timbre.export.message import as_message
from timbre.jobs.job import Job
from timbre.texts import text
from timbre.transcribe.transcript import Transcript

log = logging.getLogger(__name__)

WAITING = "\U0001f440"
WORKING = "\u270d"
DONE = "\U0001f44d"
FAILED = "\U0001f937"


async def react(bot: Bot, chat_id: int, message_id: int, emoji: str | None) -> bool:
    reaction = [ReactionTypeEmoji(emoji=emoji)] if emoji else []
    try:
        await bot.set_message_reaction(chat_id=chat_id, message_id=message_id, reaction=reaction)
    except TelegramForbiddenError:
        return False
    except AiogramError as error:
        log.warning("reaction refused in chat %s: %s", chat_id, error)
    return True


async def reply_transcript(bot: Bot, job: Job, transcript: Transcript, folder: Path) -> None:
    message = as_message(transcript, job.settings.timestamps)
    if len(message) <= MAX_MESSAGE:
        await reply_text(bot, job, message)
        return
    settings = job.settings
    document = write_file(transcript, settings.file_format, settings.timestamps, job.recorded_at, folder)
    await reply_file(bot, job, document, text("file_caption", job.lang))


async def reply_text(bot: Bot, job: Job, message: str) -> None:
    await _send(lambda: bot.send_message(job.chat_id, message, reply_parameters=_reply_to(job)))


async def reply_file(bot: Bot, job: Job, path: Path, caption: str) -> None:
    await _send(
        lambda: bot.send_document(
            job.chat_id, FSInputFile(path), caption=caption, reply_parameters=_reply_to(job)
        )
    )


async def _send(request: Callable[[], Awaitable[object]]) -> None:
    try:
        await request()
    except TelegramRetryAfter as flood:
        log.warning("Telegram asks to wait %ss before replying", flood.retry_after)
        await asyncio.sleep(flood.retry_after)
        await request()


def is_reply_target_gone(error: Exception) -> bool:
    return isinstance(error, TelegramBadRequest) and "message to be replied not found" in error.message


def _reply_to(job: Job) -> ReplyParameters:
    return ReplyParameters(message_id=job.message_id, allow_sending_without_reply=job.private)
