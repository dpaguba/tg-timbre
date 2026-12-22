import pytest

from timbre.texts import PROFILE, TEXTS, text

UKRAINIAN = [*TEXTS["uk"].values(), *PROFILE["uk"].values()]


@pytest.mark.parametrize("outdated", ["відеоповідомлен", "часові мітки", "Часові мітки", " MB"])
def test_ukrainian_copy_uses_the_same_words_everywhere(outdated):
    assert [value for value in UKRAINIAN if outdated in value] == []


def test_texts_have_the_same_keys_and_fall_back_to_english():
    assert TEXTS["uk"].keys() == TEXTS["en"].keys()
    assert text("error", "de") == text("error", None) == TEXTS["en"]["error"]
    assert text("error", "uk") == TEXTS["uk"]["error"]
