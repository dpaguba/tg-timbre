import pytest

from tests.fakes import make_job
from timbre.chat.outcome import Failed, Feedback, Gone, Refused, Sent, feedback
from timbre.texts import text

DONE = "\U0001f44d"
FAILED = "\U0001f937"


@pytest.mark.parametrize("private", [True, False])
def test_sent_transcript_gets_a_thumbs_up_and_no_text(private):
    assert feedback(Sent(), make_job(private=private)) == Feedback(DONE, None)


@pytest.mark.parametrize(
    ("outcome", "key"),
    [
        (Refused("too_long"), "too_long"),
        (Refused("no_audio"), "no_audio"),
        (Refused("no_speech"), "no_speech"),
        (Failed(), "error"),
    ],
)
def test_private_chat_is_told_why_it_failed(outcome, key):
    assert feedback(outcome, make_job(lang="uk")) == Feedback(FAILED, text(key, "uk"))


@pytest.mark.parametrize("outcome", [Refused("too_big"), Failed()])
def test_group_only_gets_a_shrug(outcome):
    assert feedback(outcome, make_job(private=False)) == Feedback(FAILED, None)


@pytest.mark.parametrize("private", [True, False])
def test_gone_recording_gets_nothing(private):
    assert feedback(Gone(), make_job(private=private)) == Feedback(None, None)
