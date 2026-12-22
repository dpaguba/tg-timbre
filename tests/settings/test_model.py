import pytest

from timbre.settings.model import ChatSettings, toggle_language


def test_toggle_language_adds_and_removes_in_list_order():
    settings = toggle_language(toggle_language(ChatSettings(), "uk"), "en")

    assert settings.languages == ("en", "uk")
    assert toggle_language(settings, "en").languages == ("uk",)


def test_settings_survive_json():
    settings = ChatSettings(
        languages=("uk", "de"), model="medium", file_format="docx", timestamps=True, auto=True
    )

    assert ChatSettings.from_json(settings.to_json()) == settings


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '{"model": 5, "extra": 1}',
        "not json",
        "",
        "null",
        "[1, 2]",
        "[" * 100_000,
        '{"model": "huge", "file_format": "pdf", "languages": ["xx"]}',
        '{"model": [], "file_format": {}, "languages": "en", "timestamps": 1, "auto": "yes"}',
        '{"languages": ["en", {}]}',
    ],
)
def test_broken_or_old_json_falls_back_to_defaults(raw):
    assert ChatSettings.from_json(raw) == ChatSettings()


def test_one_bad_field_keeps_the_good_ones():
    settings = ChatSettings.from_json('{"model": "huge", "auto": true, "languages": ["uk"]}')

    assert settings == ChatSettings(auto=True, languages=("uk",))
