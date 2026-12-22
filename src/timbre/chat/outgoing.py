import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.types import FSInputFile, ReactionTypeEmoji, ReplyParameters

from timbre.jobs.job import Job

log = logging.getLogger(__name__)

WAITING = "\U0001f440"
WORKING = "\u270d"
DONE = "\U0001f44d"
FAILED = "\U0001f937"


async def react(bot: Bot, chat_id: int, message_id: int, emoji: str | None) -> None:
    reaction = [ReactionTypeEmoji(emoji=emoji)] if emoji else []
    try:
        await bot.set_message_reaction(chat_id=chat_id, message_id=message_id, reaction=reaction)
    except TelegramAPIError as error:
        log.warning("reaction refused in chat %s: %s", chat_id, error)


async def reply_text(bot: Bot, job: Job, text: str) -> None:
    await _send(lambda: bot.send_message(job.chat_id, text, reply_parameters=_reply_to(job)))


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
