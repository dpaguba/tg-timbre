import logging
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SetMyName

from timbre.profile import sync_profile
from timbre.texts import NAME, PROFILE


class FakeBot:
    def __init__(self) -> None:
        self.stored: dict[tuple[str, str | None], str] = {}
        self.sets: list[tuple[str, str | None]] = []

    def _set(self, field, value, language_code):
        self.stored[(field, language_code)] = value
        self.sets.append((field, language_code))

    async def get_my_name(self, language_code=None):
        return SimpleNamespace(name=self.stored.get(("name", language_code), ""))

    async def set_my_name(self, name, language_code=None):
        self._set("name", name, language_code)

    async def get_my_short_description(self, language_code=None):
        return SimpleNamespace(short_description=self.stored.get(("short", language_code), ""))

    async def set_my_short_description(self, short_description, language_code=None):
        self._set("short", short_description, language_code)

    async def get_my_description(self, language_code=None):
        return SimpleNamespace(description=self.stored.get(("description", language_code), ""))

    async def set_my_description(self, description, language_code=None):
        self._set("description", description, language_code)


async def test_sets_name_and_both_languages_of_descriptions():
    bot = FakeBot()
    await sync_profile(bot)
    assert bot.stored[("name", None)] == NAME
    assert bot.stored[("short", None)] == PROFILE["en"]["short_description"]
    assert bot.stored[("description", None)] == PROFILE["en"]["description"]
    assert bot.stored[("short", "uk")] == PROFILE["uk"]["short_description"]
    assert bot.stored[("description", "uk")] == PROFILE["uk"]["description"]


async def test_sends_nothing_when_profile_is_already_up_to_date():
    bot = FakeBot()
    await sync_profile(bot)
    bot.sets.clear()
    await sync_profile(bot)
    assert bot.sets == []


def test_name_fits_telegram_limit():
    assert len(NAME) <= 64


@pytest.mark.parametrize("language", ["en", "uk"])
def test_descriptions_fit_telegram_limits(language):
    assert len(PROFILE[language]["short_description"]) <= 120
    assert len(PROFILE[language]["description"]) <= 512


def test_profile_has_no_em_dashes():
    texts = [NAME] + [value for language in PROFILE.values() for value in language.values()]
    assert all("\u2014" not in value for value in texts)


async def test_a_refused_profile_update_does_not_stop_the_start(caplog):
    class RefusingBot(FakeBot):
        async def set_my_name(self, name, language_code=None):
            raise TelegramBadRequest(SetMyName(name=name), "Bad Request: too many requests")

    with caplog.at_level(logging.WARNING):
        await sync_profile(RefusingBot())

    assert "could not update the bot profile" in caplog.text
