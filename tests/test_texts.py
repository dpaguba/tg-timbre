import pytest

from timbre.texts import PROFILE, TEXTS

UKRAINIAN = [*TEXTS["uk"].values(), *PROFILE["uk"].values()]


@pytest.mark.parametrize("outdated", ["відеоповідомлен", "часові мітки", "Часові мітки", " MB"])
def test_ukrainian_copy_uses_the_same_words_everywhere(outdated):
    assert [value for value in UKRAINIAN if outdated in value] == []
