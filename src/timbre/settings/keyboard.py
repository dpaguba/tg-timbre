from collections.abc import Sequence
from dataclasses import replace
from typing import Literal

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from timbre.export.formats import FILE_FORMATS, FileFormat
from timbre.settings.model import LANGUAGE_CODES, ChatSettings, toggle_language
from timbre.texts import text
from timbre.transcribe.languages import LANGUAGES, MODELS, pick_model

Screen = Literal["menu", "languages", "models", "formats"]
Keyboard = list[list[InlineKeyboardButton]]

FORMAT_NAMES: dict[FileFormat, str] = {"txt": "TXT", "md": "Markdown", "docx": "Word (DOCX)"}
NEXT_SCREENS: dict[str, Screen] = {
    "languages": "languages",
    "language": "languages",
    "any_language": "languages",
    "models": "models",
    "formats": "formats",
}
SELECTED = "✓ "


class SettingsCallback(CallbackData, prefix="set"):
    action: str
    value: str = ""


def apply(
    settings: ChatSettings,
    callback: SettingsCallback,
    allowed_models: Sequence[str] = MODELS,
) -> ChatSettings:
    value = callback.value
    match callback.action:
        case "language" if value in LANGUAGE_CODES:
            settings = toggle_language(settings, value)
        case "any_language":
            settings = replace(settings, languages=())
        case "model" if value in allowed_models:
            settings = replace(settings, model=value)
        case "format" if value in FILE_FORMATS:
            settings = replace(settings, file_format=value)
        case "timestamps":
            settings = replace(settings, timestamps=not settings.timestamps)
        case "mode":
            settings = replace(settings, auto=not settings.auto)
    return settings


def next_screen(callback: SettingsCallback) -> Screen:
    return NEXT_SCREENS.get(callback.action, "menu")


def render(
    screen: Screen,
    settings: ChatSettings,
    lang: str | None,
    in_group: bool,
    allowed_models: Sequence[str],
) -> tuple[str, InlineKeyboardMarkup]:
    settings = replace(settings, model=pick_model(settings.model, allowed_models))
    match screen:
        case "menu":
            body, keyboard = _summary(settings, lang, in_group), _menu(settings, lang, in_group)
        case "languages":
            body, keyboard = text("settings_languages_hint", lang), _languages(settings, lang)
        case "models":
            body, keyboard = text("settings_models_hint", lang), _models(settings, lang, allowed_models)
        case "formats":
            body, keyboard = text("settings_formats_hint", lang), _formats(settings, lang)
    return body, InlineKeyboardMarkup(inline_keyboard=keyboard)


def _summary(settings: ChatSettings, lang: str | None, in_group: bool) -> str:
    chosen = ", ".join(name for code, name in LANGUAGES if code in settings.languages)
    lines = [
        text("settings_languages_line", lang, value=chosen or text("settings_auto_detect", lang)),
        text("settings_model_line", lang, value=settings.model),
        text("settings_format_line", lang, value=FORMAT_NAMES[settings.file_format]),
        text("settings_timestamps_line", lang, value=_switch(settings.timestamps, lang)),
    ]
    if in_group:
        lines.append(text("settings_mode_line", lang, value=_mode(settings.auto, lang)))
    return "\n".join(lines)


def _menu(settings: ChatSettings, lang: str | None, in_group: bool) -> Keyboard:
    keyboard = [
        [_button(text("settings_languages_button", lang), "languages")],
        [_button(text("settings_model_button", lang), "models")],
        [_button(text("settings_format_button", lang), "formats")],
        [
            _button(
                text("settings_timestamps_line", lang, value=_switch(settings.timestamps, lang)),
                "timestamps",
            )
        ],
    ]
    if in_group:
        keyboard.append([_button(text("settings_mode_line", lang, value=_mode(settings.auto, lang)), "mode")])
    return keyboard


def _languages(settings: ChatSettings, lang: str | None) -> Keyboard:
    buttons = [_choice(name, code in settings.languages, "language", code) for code, name in LANGUAGES]
    keyboard = [buttons[start : start + 2] for start in range(0, len(buttons), 2)]
    keyboard.append([_button(text("settings_any_language_button", lang), "any_language")])
    keyboard.append([_back(lang)])
    return keyboard


def _models(settings: ChatSettings, lang: str | None, allowed_models: Sequence[str]) -> Keyboard:
    keyboard = [[_choice(name, name == settings.model, "model", name)] for name in allowed_models]
    keyboard.append([_back(lang)])
    return keyboard


def _formats(settings: ChatSettings, lang: str | None) -> Keyboard:
    keyboard = [
        [_choice(name, fmt == settings.file_format, "format", fmt)] for fmt, name in FORMAT_NAMES.items()
    ]
    keyboard.append([_back(lang)])
    return keyboard


def _button(label: str, action: str, value: str = "") -> InlineKeyboardButton:
    return InlineKeyboardButton(text=label, callback_data=SettingsCallback(action=action, value=value).pack())


def _choice(label: str, selected: bool, action: str, value: str) -> InlineKeyboardButton:
    return _button(SELECTED + label if selected else label, action, value)


def _back(lang: str | None) -> InlineKeyboardButton:
    return _button(text("settings_back_button", lang), "menu")


def _switch(enabled: bool, lang: str | None) -> str:
    return text("settings_on" if enabled else "settings_off", lang)


def _mode(auto: bool, lang: str | None) -> str:
    return text("settings_mode_auto" if auto else "settings_mode_request", lang)
