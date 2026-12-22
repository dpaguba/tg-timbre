import logging

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import GetFile, SendMessage, SetMessageReaction

from tests.fakes import FakeBot, FakeEngine, every_reaction, make_job, make_transcript
from timbre.chat.outcome import Failed, Gone, Refused, Sent
from timbre.chat.pipeline import Pipeline
from timbre.settings.model import ChatSettings
from timbre.transcribe.engine import TooLong

WORKING = "\u270d"


def make_pipeline(tmp_path, bot=None, engine=None, allowed=("tiny", "small")):
    bot = bot or FakeBot()
    engine = engine or FakeEngine()
    return Pipeline(bot, engine, allowed, tmp_path / "work"), bot, engine


async def test_transcript_is_sent_as_a_reply(tmp_path):
    pipeline, bot, _ = make_pipeline(tmp_path)

    assert await pipeline.handle(make_job()) == Sent()

    [sent] = bot.messages
    assert (sent["chat_id"], sent["text"]) == (100, "hello there")
    assert sent["reply_parameters"].message_id == 7
    assert bot.emojis == [WORKING]


async def test_silence_is_refused_as_no_speech(tmp_path):
    pipeline, bot, _ = make_pipeline(tmp_path, engine=FakeEngine(make_transcript("  ")))

    assert await pipeline.handle(make_job()) == Refused("no_speech")
    assert bot.messages == []


@pytest.mark.parametrize("duration", [None, 12, 1800], ids=["unknown", "short", "at the limit"])
async def test_recording_over_thirty_minutes_is_refused_after_download(tmp_path, monkeypatch, duration):
    monkeypatch.setattr("timbre.chat.pipeline.audio_length", lambda path: 1801.0)
    pipeline, bot, engine = make_pipeline(tmp_path)

    assert await pipeline.handle(make_job(duration=duration)) == Refused("too_long")
    assert len(bot.downloads) == 1
    assert engine.calls == []


async def test_recording_of_exactly_thirty_minutes_is_transcribed(tmp_path, monkeypatch):
    monkeypatch.setattr("timbre.chat.pipeline.audio_length", lambda path: 1800.0)
    pipeline, _, engine = make_pipeline(tmp_path)

    assert await pipeline.handle(make_job(duration=None)) == Sent()
    assert len(engine.calls) == 1


async def test_audio_longer_than_its_header_says_is_refused(tmp_path):
    pipeline, bot, engine = make_pipeline(tmp_path, engine=FakeEngine(TooLong()))

    assert await pipeline.handle(make_job()) == Refused("too_long")
    assert engine.calls[0][3] == 1800
    assert bot.messages == []


@pytest.mark.parametrize("media", [b"not audio", b""], ids=["unreadable", "empty"])
async def test_file_without_readable_sound_is_refused(tmp_path, media):
    pipeline, bot, engine = make_pipeline(tmp_path, bot=FakeBot(media=media))

    assert await pipeline.handle(make_job()) == Refused("no_audio")
    assert bot.messages == []
    assert engine.calls == []


async def test_download_has_time_for_twenty_megabytes(tmp_path):
    pipeline, bot, _ = make_pipeline(tmp_path)

    await pipeline.handle(make_job())

    [(_, _, options)] = bot.downloads
    assert options["timeout"] == 300


@pytest.mark.parametrize(
    ("message", "outcome"),
    [
        ("Bad Request: file is too big", Refused("too_big")),
        ("Bad Request: File Is Too Big", Refused("too_big")),
        ("Bad Request: wrong file_id or the file is temporarily unavailable", Failed()),
    ],
)
async def test_refused_download_is_told_apart_by_its_reason(tmp_path, message, outcome):
    error = TelegramBadRequest(GetFile(file_id="voice-file"), message)
    pipeline, _, engine = make_pipeline(tmp_path, bot=FakeBot(download_error=error))

    assert await pipeline.handle(make_job()) == outcome
    assert engine.calls == []


async def test_a_refused_working_mark_does_not_stop_the_transcript(tmp_path):
    error = TelegramBadRequest(SetMessageReaction(chat_id=1, message_id=1), "Bad Request: REACTION_INVALID")
    pipeline, bot, _ = make_pipeline(tmp_path, bot=FakeBot(reaction_errors=every_reaction(error)))

    assert await pipeline.handle(make_job()) == Sent()
    assert [sent["text"] for sent in bot.messages] == ["hello there"]


def kicked_error():
    return TelegramForbiddenError(
        SetMessageReaction(chat_id=1, message_id=1), "Forbidden: bot was kicked from the group chat"
    )


async def test_chat_the_bot_cannot_reach_is_gone_before_the_download(tmp_path, caplog):
    pipeline, bot, engine = make_pipeline(tmp_path, bot=FakeBot(reaction_errors={WORKING: kicked_error()}))

    with caplog.at_level(logging.INFO, logger="timbre"):
        assert await pipeline.handle(make_job(private=False)) == Gone()

    assert bot.downloads == []
    assert engine.calls == []
    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert "chat=100 message=7" in record.getMessage()


async def test_deleted_recording_in_a_group_is_gone_with_one_log_line(tmp_path, caplog):
    error = TelegramBadRequest(
        SendMessage(chat_id=1, text="x"), "Bad Request: message to be replied not found"
    )
    pipeline, bot, _ = make_pipeline(tmp_path, bot=FakeBot(send_error=error))

    with caplog.at_level(logging.INFO, logger="timbre"):
        assert await pipeline.handle(make_job(private=False)) == Gone()

    assert bot.messages == []
    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert "chat=100 message=7" in record.getMessage()


async def test_deleted_recording_in_a_private_chat_is_a_failure(tmp_path):
    error = TelegramBadRequest(
        SendMessage(chat_id=1, text="x"), "Bad Request: message to be replied not found"
    )
    pipeline, _, _ = make_pipeline(tmp_path, bot=FakeBot(send_error=error))

    assert await pipeline.handle(make_job()) == Failed()


async def test_flood_control_twice_in_a_row_is_a_failure(tmp_path, monkeypatch):
    async def nap(seconds):
        pass

    monkeypatch.setattr("asyncio.sleep", nap)
    flood = TelegramRetryAfter(SendMessage(chat_id=1, text="x"), "Flood control exceeded", retry_after=17)
    pipeline, bot, _ = make_pipeline(tmp_path, bot=FakeBot(send_errors=[flood, flood]))

    assert await pipeline.handle(make_job()) == Failed()
    assert bot.messages == []


async def test_hidden_model_falls_back_to_first_allowed(tmp_path):
    pipeline, _, engine = make_pipeline(tmp_path)

    await pipeline.handle(make_job(settings=ChatSettings(model="large-v3", languages=("uk", "de"))))

    [(_, model, languages, _)] = engine.calls
    assert model == "tiny"
    assert languages == ("uk", "de")


@pytest.mark.parametrize("engine", [FakeEngine(), FakeEngine(RuntimeError("boom"))], ids=["sent", "failed"])
async def test_downloaded_files_are_deleted_afterwards(tmp_path, engine):
    pipeline, _, _ = make_pipeline(tmp_path, engine=engine)

    await pipeline.handle(make_job())

    assert list((tmp_path / "work").iterdir()) == []


async def test_failure_is_logged_with_its_error(tmp_path, caplog):
    pipeline, _, _ = make_pipeline(tmp_path, engine=FakeEngine(RuntimeError("boom")))

    with caplog.at_level(logging.INFO, logger="timbre"):
        assert await pipeline.handle(make_job(id=5)) == Failed()

    [failure, _] = caplog.records
    assert failure.getMessage() == "job 5 failed"
    assert failure.exc_info[1].args == ("boom",)


async def test_each_job_logs_one_line_without_the_transcript(tmp_path, caplog):
    pipeline, _, _ = make_pipeline(tmp_path)

    with caplog.at_level(logging.INFO, logger="timbre"):
        await pipeline.handle(make_job())

    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert record.getMessage().startswith("chat=100 model=small audio=1s spent=")
    assert "hello" not in caplog.text
