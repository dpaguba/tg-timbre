import pytest

from timbre.settings.keyboard import SettingsCallback, apply, next_screen, render
from timbre.settings.model import ChatSettings
from timbre.texts import TEXTS
from timbre.transcribe.languages import LANGUAGES, MODELS

SCREENS = ("menu", "languages", "models", "formats")


def rows(screen, settings=None, in_group=False, allowed_models=MODELS):
    _, markup = render(screen, settings or ChatSettings(), "en", in_group, allowed_models)
    return [[button.text for button in row] for row in markup.inline_keyboard]


def labels(screen, **options):
    return [label for row in rows(screen, **options) for label in row]


def actions(screen, **options):
    settings = options.get("settings", ChatSettings())
    _, markup = render(screen, settings, "en", options.get("in_group", False), MODELS)
    return [SettingsCallback.unpack(button.callback_data) for row in markup.inline_keyboard for button in row]


def test_selected_languages_are_marked():
    buttons = labels("languages", settings=ChatSettings(languages=("uk",)))

    assert "✓ Українська" in buttons
    assert "English" in buttons


def test_languages_are_shown_in_two_columns():
    layout = rows("languages")

    assert layout[:-2] == [
        [LANGUAGES[index][1], LANGUAGES[index + 1][1]] for index in range(0, len(LANGUAGES), 2)
    ]
    assert layout[-2:] == [["Any language"], ["« Back"]]


def test_any_language_clears_the_selection():
    settings = ChatSettings(languages=("en", "uk"))

    assert apply(settings, SettingsCallback(action="any_language")).languages == ()


def test_only_allowed_models_are_offered():
    assert labels("models", allowed_models=("tiny", "small")) == ["tiny", "✓ small", "« Back"]


def test_current_file_format_is_marked():
    assert labels("formats") == ["TXT", "✓ Markdown", "Word (DOCX)", "« Back"]


def test_mode_button_only_in_groups():
    private = [callback.action for callback in actions("menu")]
    group = [callback.action for callback in actions("menu", in_group=True)]

    assert private == ["languages", "models", "formats", "timestamps"]
    assert group == ["languages", "models", "formats", "timestamps", "mode"]


@pytest.mark.parametrize(
    ("settings", "timestamps", "mode"),
    [
        (ChatSettings(), "Timestamps: off", "Mode: on request"),
        (ChatSettings(timestamps=True, auto=True), "Timestamps: on", "Mode: automatic"),
    ],
)
def test_toggle_buttons_show_the_current_state(settings, timestamps, mode):
    assert labels("menu", settings=settings, in_group=True)[-2:] == [timestamps, mode]


def test_menu_text_summarises_current_settings():
    settings = ChatSettings(languages=("uk", "en"), model="medium", timestamps=True, auto=True)

    body, _ = render("menu", settings, "en", True, MODELS)

    assert body.splitlines() == [
        "Languages: English, Українська",
        "Model: medium",
        "File format: Markdown",
        "Timestamps: on",
        "Mode: automatic",
    ]


def test_private_menu_text_in_ukrainian():
    body, _ = render("menu", ChatSettings(), "uk", False, MODELS)

    assert body.splitlines() == [
        "Мови: автовизначення",
        "Модель: small",
        "Формат файлу: Markdown",
        "Часові мітки: вимкнено",
    ]


@pytest.mark.parametrize("lang", ["en", "uk"])
@pytest.mark.parametrize("screen", SCREENS)
def test_every_button_fits_telegram_callback_limit(screen, lang):
    _, markup = render(screen, ChatSettings(), lang, True, MODELS)

    assert all(len(button.callback_data.encode()) <= 64 for row in markup.inline_keyboard for button in row)


@pytest.mark.parametrize(
    ("action", "value", "field", "expected"),
    [
        ("language", "de", "languages", ("de",)),
        ("model", "tiny", "model", "tiny"),
        ("format", "docx", "file_format", "docx"),
        ("timestamps", "", "timestamps", True),
        ("mode", "", "auto", True),
    ],
)
def test_apply_changes_one_setting(action, value, field, expected):
    changed = apply(ChatSettings(), SettingsCallback(action=action, value=value))

    assert getattr(changed, field) == expected


@pytest.mark.parametrize(
    ("action", "value"),
    [("model", "huge"), ("model", "medium"), ("language", "xx"), ("format", "pdf"), ("unknown", "")],
)
def test_apply_ignores_stale_or_forged_data(action, value):
    settings = ChatSettings(languages=("uk",))

    assert apply(settings, SettingsCallback(action=action, value=value), ("tiny", "small")) == settings


@pytest.mark.parametrize(
    ("action", "screen"),
    [
        ("menu", "menu"),
        ("languages", "languages"),
        ("language", "languages"),
        ("any_language", "languages"),
        ("models", "models"),
        ("model", "menu"),
        ("formats", "formats"),
        ("format", "menu"),
        ("timestamps", "menu"),
        ("mode", "menu"),
        ("unknown", "menu"),
    ],
)
def test_next_screen(action, screen):
    assert next_screen(SettingsCallback(action=action)) == screen


def test_both_languages_have_the_same_strings():
    assert TEXTS["en"].keys() == TEXTS["uk"].keys()


def test_menu_and_models_screen_show_the_model_that_will_be_used():
    settings = ChatSettings(model="large-v3")

    body, _ = render("menu", settings, "en", False, ("tiny", "small"))

    assert "Model: tiny" in body.splitlines()
    assert labels("models", settings=settings, allowed_models=("tiny", "small")) == [
        "✓ tiny",
        "small",
        "« Back",
    ]
