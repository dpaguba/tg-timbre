import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from timbre.texts import NAME, PROFILE

log = logging.getLogger(__name__)

PROFILE_LANGUAGES: dict[str, str | None] = {"en": None, "uk": "uk"}


async def sync_profile(bot: Bot) -> None:
    try:
        await _sync_name(bot)
        for language, code in PROFILE_LANGUAGES.items():
            await _sync_descriptions(bot, PROFILE[language], code)
    except TelegramAPIError as error:
        log.warning("could not update the bot profile: %s", error)


async def _sync_name(bot: Bot) -> None:
    if (await bot.get_my_name()).name != NAME:
        await bot.set_my_name(name=NAME)
        log.info("profile: name updated")


async def _sync_descriptions(bot: Bot, wanted: dict[str, str], code: str | None) -> None:
    short = await bot.get_my_short_description(language_code=code)
    if short.short_description != wanted["short_description"]:
        await bot.set_my_short_description(short_description=wanted["short_description"], language_code=code)
        log.info("profile: short description updated (%s)", code or "default")
    full = await bot.get_my_description(language_code=code)
    if full.description != wanted["description"]:
        await bot.set_my_description(description=wanted["description"], language_code=code)
        log.info("profile: description updated (%s)", code or "default")
