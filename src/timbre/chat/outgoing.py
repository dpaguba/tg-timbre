import logging
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import FSInputFile, ReactionTypeEmoji, ReplyParameters

log = logging.getLogger(__name__)

WAITING = "\U0001f440"
WORKING = "\u270d"
FAILED = "\U0001f937"


async def react(bot: Bot, chat_id: int, message_id: int, emoji: str | None) -> None:
    reaction = [ReactionTypeEmoji(emoji=emoji)] if emoji else []
    try:
        await bot.set_message_reaction(chat_id=chat_id, message_id=message_id, reaction=reaction)
    except TelegramAPIError as error:
        log.warning("reaction refused in chat %s: %s", chat_id, error)


async def reply_text(bot: Bot, chat_id: int, message_id: int, text: str) -> None:
    await bot.send_message(chat_id, text, reply_parameters=_reply_to(message_id))


async def reply_file(bot: Bot, chat_id: int, message_id: int, path: Path, caption: str) -> None:
    await bot.send_document(
        chat_id, FSInputFile(path), caption=caption, reply_parameters=_reply_to(message_id)
    )


def _reply_to(message_id: int) -> ReplyParameters:
    return ReplyParameters(message_id=message_id, allow_sending_without_reply=True)
