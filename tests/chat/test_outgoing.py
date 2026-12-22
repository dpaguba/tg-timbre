import logging

import pytest
from aiogram.exceptions import ClientDecodeError, TelegramRetryAfter
from aiogram.methods import SendMessage

from tests.fakes import FakeBot, every_reaction, make_job, make_transcript
from timbre.chat.outgoing import react, reply_transcript
from timbre.settings.model import ChatSettings
from timbre.texts import text


async def test_a_reaction_answered_with_a_gateway_page_is_only_logged(caplog):
    error = ClientDecodeError("Failed to decode object", ValueError("not json"), "<html>502</html>")
    bot = FakeBot(reaction_errors=every_reaction(error))

    with caplog.at_level(logging.WARNING, logger="timbre"):
        await react(bot, 100, 7, "\U0001f44d")

    assert "reaction refused in chat 100" in caplog.text


@pytest.mark.parametrize("private", [True, False])
async def test_group_reply_is_not_sent_without_its_recording(tmp_path, private):
    bot = FakeBot()

    await reply_transcript(bot, make_job(private=private), make_transcript("hi"), tmp_path)

    [sent] = bot.messages
    assert sent["reply_parameters"].message_id == 7
    assert sent["reply_parameters"].allow_sending_without_reply is private


async def test_long_transcript_goes_as_a_file_in_the_chosen_format(tmp_path):
    bot = FakeBot()
    job = make_job(settings=ChatSettings(file_format="docx"), lang="uk")

    await reply_transcript(bot, job, make_transcript("a" * 5000), tmp_path)

    [sent] = bot.documents
    assert sent["name"] == "transcript-2026-12-22-1305.docx"
    assert sent["content"].startswith(b"PK")
    assert sent["caption"] == text("file_caption", "uk")
    assert sent["reply_parameters"].message_id == 7
    assert bot.messages == []


async def test_timestamps_count_towards_the_message_limit(tmp_path):
    bot = FakeBot()
    transcript = make_transcript(*["a" * 39] * 100)

    await reply_transcript(bot, make_job(), transcript, tmp_path)
    await reply_transcript(bot, make_job(settings=ChatSettings(timestamps=True)), transcript, tmp_path)

    assert [len(sent["text"]) for sent in bot.messages] == [3999]
    assert [sent["name"] for sent in bot.documents] == ["transcript-2026-12-22-1305.md"]


async def test_message_of_exactly_the_limit_is_not_a_file(tmp_path):
    bot = FakeBot()

    await reply_transcript(bot, make_job(), make_transcript("a" * 4096), tmp_path)

    assert len(bot.messages) == 1
    assert bot.documents == []


def flood_error():
    return TelegramRetryAfter(SendMessage(chat_id=1, text="x"), "Flood control exceeded", retry_after=17)


@pytest.fixture
def naps(monkeypatch):
    slept = []

    async def nap(seconds):
        slept.append(seconds)

    monkeypatch.setattr("asyncio.sleep", nap)
    return slept


async def test_flood_control_delays_the_transcript(tmp_path, naps):
    bot = FakeBot(send_errors=[flood_error()])

    await reply_transcript(bot, make_job(), make_transcript("hello there"), tmp_path)

    assert naps == [17]
    assert [sent["text"] for sent in bot.messages] == ["hello there"]


async def test_flood_control_delays_the_file(tmp_path, naps):
    bot = FakeBot(send_errors=[flood_error()])

    await reply_transcript(bot, make_job(), make_transcript("a" * 5000), tmp_path)

    assert naps == [17]
    assert len(bot.documents) == 1


async def test_sending_is_retried_only_once(tmp_path, naps):
    bot = FakeBot(send_errors=[flood_error(), flood_error()])

    with pytest.raises(TelegramRetryAfter):
        await reply_transcript(bot, make_job(), make_transcript("hello there"), tmp_path)

    assert naps == [17]
    assert bot.messages == []
