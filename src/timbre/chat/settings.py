import logging
from collections.abc import Sequence

from aiogram import Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from timbre.chat.incoming import IN_GROUP, language_of
from timbre.settings.keyboard import SettingsCallback, apply, next_screen, render
from timbre.settings.store import SettingsStore

log = logging.getLogger(__name__)

router = Router(name="settings")


@router.message(Command("settings"))
async def on_settings_command(
    message: Message, settings_store: SettingsStore, allowed_models: Sequence[str]
) -> None:
    settings = await settings_store.get(message.chat.id)
    body, markup = render("menu", settings, language_of(message), _in_group(message), allowed_models)
    await message.answer(body, reply_markup=markup)


@router.callback_query(SettingsCallback.filter())
async def on_settings_button(
    callback: CallbackQuery,
    callback_data: SettingsCallback,
    settings_store: SettingsStore,
    allowed_models: Sequence[str],
) -> None:
    try:
        message = callback.message
        if isinstance(message, Message):
            current = await settings_store.get(message.chat.id)
            settings = apply(current, callback_data, allowed_models)
            if settings != current:
                await settings_store.save(message.chat.id, settings)
            await _redraw(
                message,
                *render(
                    next_screen(callback_data),
                    settings,
                    callback.from_user.language_code,
                    _in_group(message),
                    allowed_models,
                ),
            )
    finally:
        await _answer(callback)


async def _answer(callback: CallbackQuery) -> None:
    try:
        await callback.answer()
    except TelegramAPIError as error:
        log.warning("callback was not answered: %s", error)


async def _redraw(message: Message, body: str, markup: InlineKeyboardMarkup) -> None:
    try:
        await message.edit_text(body, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in error.message:
            raise


def _in_group(message: Message) -> bool:
    return bool(IN_GROUP.resolve(message))
