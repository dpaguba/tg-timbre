import asyncio
import logging
from contextlib import suppress
from dataclasses import replace

import pytest
from aiogram.exceptions import (
    ClientDecodeError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.methods import GetFile, SendMessage, SetMessageReaction

from tests.fakes import FakeBot, FakeEngine, every_reaction, make_job, make_transcript
from timbre.chat.worker import Worker
from timbre.jobs.store import JobStore
from timbre.settings.model import ChatSettings
from timbre.texts import TEXTS, text
from timbre.transcribe.languages import pick_model

WAITING = "\U0001f440"
WORKING = "\u270d"
DONE = "\U0001f44d"
FAILED = "\U0001f937"


def make_worker(database, bot=None, engine=None, allowed=("tiny", "small")):
    bot = bot or FakeBot()
    engine = engine or FakeEngine()
    store = JobStore(database)
    return Worker(bot, engine, store, allowed, database.parent / "work"), bot, engine, store


def too_big_error():
    return TelegramBadRequest(GetFile(file_id="voice-file"), "Bad Request: file is too big")


async def test_short_transcript_is_sent_as_a_reply(database):
    worker, bot, _, _ = make_worker(database)

    await worker.process(make_job())

    [sent] = bot.messages
    assert sent["chat_id"] == 100
    assert sent["text"] == "hello there"
    assert sent["reply_parameters"].message_id == 7
    assert sent["reply_parameters"].allow_sending_without_reply is True
    assert bot.documents == []


async def test_reactions_go_working_then_done(database):
    worker, bot, _, _ = make_worker(database)

    await worker.process(make_job())

    assert bot.reactions == [(100, 7, WORKING), (100, 7, DONE)]


async def test_submit_marks_the_message_as_waiting_and_stores_it(database):
    worker, bot, engine, store = make_worker(database)

    await worker.submit(make_job())

    assert bot.emojis == [WAITING]
    [stored] = await store.pending()
    assert stored.message_id == 7
    assert engine.calls == []


async def test_resume_picks_up_stored_jobs(database):
    worker, _, _, store = make_worker(database)
    await store.add(make_job())
    await store.add(make_job(message_id=8))

    assert await worker.resume() == 2


@pytest.mark.parametrize("requeue", ["submit", "resume"])
async def test_recording_already_in_the_queue_is_not_taken_twice(database, requeue):
    worker, bot, _, store = make_worker(database)
    if requeue == "resume":
        await store.add(make_job())
        await worker.resume()
    else:
        await worker.submit(make_job())
    reactions = list(bot.reactions)

    await worker.submit(make_job())

    assert bot.reactions == reactions
    assert len(await store.pending()) == 1


async def test_recording_being_transcribed_is_not_taken_twice(database):
    worker, bot, _, store = make_worker(database)

    class ResubmittingBot(FakeBot):
        async def download(self, file_id, destination, **options):
            await worker.submit(make_job())
            await super().download(file_id, destination, **options)

    worker._bot = bot = ResubmittingBot()
    await worker.submit(make_job())
    [job] = await store.pending()

    await worker.process(job)

    assert bot.emojis == [WAITING, WORKING, DONE]
    assert await store.pending() == []


async def test_same_message_id_in_another_chat_is_taken(database):
    worker, _, _, store = make_worker(database)

    await worker.submit(make_job())
    await worker.submit(make_job(chat_id=200))

    assert len(await store.pending()) == 2


@pytest.mark.parametrize("failure", [None, RuntimeError("boom"), asyncio.CancelledError()])
async def test_finished_recording_can_be_asked_for_again(database, failure):
    engine = FakeEngine(failure or make_transcript("hi"))
    worker, _, _, store = make_worker(database, engine=engine)
    await worker.submit(make_job())
    [job] = await store.pending()
    try:
        await worker.process(job)
    except asyncio.CancelledError:
        await store.remove(job.id)

    await worker.submit(make_job())

    assert len(await store.pending()) == 1


async def test_attempt_is_stored_before_transcription(database):
    seen = []

    class PeekingEngine(FakeEngine):
        def transcribe(self, path, model, languages):
            [job] = asyncio.run(store.pending())
            seen.append(job.attempts)
            return super().transcribe(path, model, languages)

    worker, _, _, store = make_worker(database, engine=PeekingEngine())
    job = await store.add(make_job())

    await worker.process(job)

    assert seen == [1]


@pytest.mark.parametrize(("private", "replies"), [(True, [text("error", "uk")]), (False, [])])
async def test_job_that_was_started_twice_is_dropped_on_resume(database, caplog, private, replies):
    worker, bot, engine, store = make_worker(database)
    job = await store.add(make_job(attempts=2, private=private, lang="uk"))

    with caplog.at_level(logging.INFO, logger="timbre"):
        assert await worker.resume() == 0

    assert bot.emojis == [FAILED]
    assert [sent["text"] for sent in bot.messages] == replies
    assert await store.pending() == []
    [record] = caplog.records
    assert record.levelno == logging.WARNING
    assert f"job {job.id} " in record.getMessage()
    assert engine.calls == []


async def test_dropped_job_can_be_asked_for_again(database):
    worker, _, _, store = make_worker(database)
    await store.add(make_job(attempts=2))
    await worker.resume()

    await worker.submit(make_job())

    assert len(await store.pending()) == 1


async def test_job_that_was_started_once_is_resumed(database):
    worker, bot, _, store = make_worker(database)
    job = await store.add(make_job(attempts=1))

    assert await worker.resume() == 1

    assert await store.pending() == [job]
    assert bot.reactions == []


async def run_until_removed(worker, store, monkeypatch, failures=()):
    remove = store.remove
    pending_failures = list(failures)
    finished = asyncio.Event()
    removals = []

    async def tracked_remove(job_id):
        removals.append(job_id)
        if len(removals) == 2:
            finished.set()
        if pending_failures:
            raise pending_failures.pop()
        await remove(job_id)

    monkeypatch.setattr(store, "remove", tracked_remove)
    await worker.submit(make_job())
    await worker.submit(make_job(message_id=8))
    task = asyncio.create_task(worker.run())
    async with asyncio.timeout(5):
        await finished.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_run_works_through_the_queue_in_order_after_a_failure(database, monkeypatch):
    engine = FakeEngine(RuntimeError("boom"), make_transcript("second"))
    worker, bot, _, store = make_worker(database, engine=engine)

    await run_until_removed(worker, store, monkeypatch)

    assert [sent["text"] for sent in bot.messages] == [text("error", "en"), "second"]


async def test_run_survives_a_job_that_escapes_process(database, monkeypatch):
    worker, bot, _, store = make_worker(database)

    await run_until_removed(worker, store, monkeypatch, failures=[OSError("database is locked")])

    assert len(bot.messages) == 2


async def test_interrupted_job_stays_stored_for_the_next_start(database):
    bot = FakeBot(download_error=asyncio.CancelledError())
    worker, _, _, store = make_worker(database, bot=bot)
    job = await store.add(make_job())

    with pytest.raises(asyncio.CancelledError):
        await worker.process(job)

    assert await store.pending() == [replace(job, attempts=1)]
    assert list((database.parent / "work").iterdir()) == []


async def test_long_transcript_goes_as_a_file_in_the_chosen_format(database):
    engine = FakeEngine(make_transcript("a" * 5000))
    worker, bot, _, _ = make_worker(database, engine=engine)

    await worker.process(make_job(settings=ChatSettings(file_format="docx"), lang="uk"))

    [sent] = bot.documents
    assert sent["name"] == "transcript-2026-12-22-1305.docx"
    assert sent["content"].startswith(b"PK")
    assert sent["caption"] == text("file_caption", "uk")
    assert sent["reply_parameters"].message_id == 7
    assert bot.messages == []
    assert bot.emojis == [WORKING, DONE]


async def test_timestamps_count_towards_the_message_limit(database):
    engine = FakeEngine(make_transcript(*["a" * 39] * 100))
    worker, bot, _, _ = make_worker(database, engine=engine)

    await worker.process(make_job())
    await worker.process(make_job(settings=ChatSettings(timestamps=True)))

    assert [len(sent["text"]) for sent in bot.messages] == [3999]
    assert [sent["name"] for sent in bot.documents] == ["transcript-2026-12-22-1305.md"]


async def test_message_of_exactly_the_limit_is_not_a_file(database):
    engine = FakeEngine(make_transcript("a" * 4096))
    worker, bot, _, _ = make_worker(database, engine=engine)

    await worker.process(make_job())

    assert len(bot.messages) == 1
    assert bot.documents == []


async def test_silence_gets_no_speech_reply(database):
    engine = FakeEngine(make_transcript("  "))
    worker, bot, _, _ = make_worker(database, engine=engine)

    await worker.process(make_job())

    assert [sent["text"] for sent in bot.messages] == [text("no_speech", "en")]
    assert bot.emojis == [WORKING, FAILED]


async def test_document_over_thirty_minutes_is_refused_after_download(database, monkeypatch):
    monkeypatch.setattr("timbre.chat.worker.probe_duration", lambda path: 1801.0)
    worker, bot, engine, _ = make_worker(database)

    await worker.process(make_job(kind="document", duration=None))

    assert [sent["text"] for sent in bot.messages] == [text("too_long", "en")]
    assert bot.emojis == [WORKING, FAILED]
    assert len(bot.downloads) == 1
    assert engine.calls == []


async def test_document_of_exactly_thirty_minutes_is_transcribed(database, monkeypatch):
    monkeypatch.setattr("timbre.chat.worker.probe_duration", lambda path: 1800.0)
    worker, _, engine, _ = make_worker(database)

    await worker.process(make_job(kind="document", duration=None))

    assert len(engine.calls) == 1


async def test_download_has_time_for_twenty_megabytes(database):
    worker, bot, _, _ = make_worker(database)

    await worker.process(make_job())

    [(_, _, options)] = bot.downloads
    assert options["timeout"] == 300


async def test_too_big_download_is_explained_in_private(database):
    worker, bot, engine, _ = make_worker(database, bot=FakeBot(download_error=too_big_error()))

    await worker.process(make_job(lang="uk"))

    assert [sent["text"] for sent in bot.messages] == [text("too_big", "uk")]
    assert bot.emojis == [WORKING, FAILED]
    assert engine.calls == []


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("Bad Request: File Is Too Big", "too_big"),
        ("Bad Request: wrong file_id or the file is temporarily unavailable", "error"),
    ],
)
async def test_refused_download_is_explained_by_its_reason(database, message, reason):
    error = TelegramBadRequest(GetFile(file_id="voice-file"), message)
    worker, bot, _, _ = make_worker(database, bot=FakeBot(download_error=error))

    await worker.process(make_job())

    assert [sent["text"] for sent in bot.messages] == [text(reason, "en")]
    assert bot.emojis == [WORKING, FAILED]


async def test_group_failures_only_react(database):
    engine = FakeEngine(RuntimeError("boom"))
    worker, bot, _, _ = make_worker(database, engine=engine)

    await worker.process(make_job(private=False))

    assert bot.emojis == [WORKING, FAILED]
    assert bot.messages == []


async def test_failed_reaction_does_not_stop_the_reply(database):
    error = TelegramBadRequest(SetMessageReaction(chat_id=1, message_id=1), "Bad Request: REACTION_INVALID")
    worker, bot, _, _ = make_worker(database, bot=FakeBot(reaction_errors=every_reaction(error)))

    await worker.process(make_job())

    assert [sent["text"] for sent in bot.messages] == ["hello there"]


async def test_failed_error_reply_still_finishes_the_job(database):
    error = TelegramForbiddenError(SendMessage(chat_id=1, text="x"), "Forbidden: bot was blocked")
    worker, bot, _, store = make_worker(database, bot=FakeBot(send_error=error))
    job = await store.add(make_job())

    await worker.process(job)

    assert await store.pending() == []
    assert bot.emojis == [WORKING, FAILED]


async def test_deleted_recording_in_a_group_ends_the_job_quietly(database, caplog):
    error = TelegramBadRequest(
        SendMessage(chat_id=1, text="x"), "Bad Request: message to be replied not found"
    )
    worker, bot, _, store = make_worker(database, bot=FakeBot(send_error=error))
    job = await store.add(make_job(private=False))

    with caplog.at_level(logging.INFO, logger="timbre"):
        await worker.process(job)

    assert bot.messages == []
    assert bot.emojis == [WORKING]
    assert await store.pending() == []
    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert "chat=100" in record.getMessage()
    assert "message=7" in record.getMessage()


async def test_group_reply_is_not_sent_without_its_recording(database):
    worker, bot, _, _ = make_worker(database)

    await worker.process(make_job(private=False))

    [sent] = bot.messages
    assert sent["reply_parameters"].allow_sending_without_reply is False


def flood_error():
    return TelegramRetryAfter(SendMessage(chat_id=1, text="x"), "Flood control exceeded", retry_after=17)


@pytest.fixture
def naps(monkeypatch):
    slept = []

    async def nap(seconds):
        slept.append(seconds)

    monkeypatch.setattr("asyncio.sleep", nap)
    return slept


async def test_flood_control_delays_the_transcript(database, naps):
    worker, bot, _, _ = make_worker(database, bot=FakeBot(send_errors=[flood_error()]))

    await worker.process(make_job())

    assert naps == [17]
    assert [sent["text"] for sent in bot.messages] == ["hello there"]
    assert bot.emojis == [WORKING, DONE]


async def test_flood_control_delays_the_file(database, naps):
    engine = FakeEngine(make_transcript("a" * 5000))
    bot = FakeBot(send_errors=[flood_error()])
    worker, _, _, _ = make_worker(database, bot=bot, engine=engine)

    await worker.process(make_job())

    assert naps == [17]
    assert len(bot.documents) == 1
    assert bot.emojis == [WORKING, DONE]


async def test_sending_is_retried_only_once(database, naps):
    bot = FakeBot(send_errors=[flood_error(), flood_error()])
    worker, _, _, _ = make_worker(database, bot=bot)

    await worker.process(make_job())

    assert naps == [17]
    assert [sent["text"] for sent in bot.messages] == [text("error", "en")]


async def test_hidden_model_falls_back_to_first_allowed(database):
    worker, _, engine, _ = make_worker(database)

    await worker.process(make_job(settings=ChatSettings(model="large-v3", languages=("uk", "de"))))

    [(_, model, languages)] = engine.calls
    assert model == "tiny"
    assert languages == ("uk", "de")


def test_allowed_model_is_kept():
    assert pick_model("small", ("tiny", "small")) == "small"


async def test_job_and_files_are_cleaned_up_after_failure(database):
    engine = FakeEngine(RuntimeError("boom"))
    worker, _, _, store = make_worker(database, engine=engine)
    job = await store.add(make_job())

    await worker.process(job)

    assert await store.pending() == []
    assert list((database.parent / "work").iterdir()) == []


async def test_each_job_logs_one_line_without_the_transcript(database, caplog):
    worker, _, _, _ = make_worker(database)

    with caplog.at_level(logging.INFO, logger="timbre"):
        await worker.process(make_job())

    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert record.getMessage().startswith("chat=100 model=small audio=12s spent=")
    assert "hello" not in caplog.text


def test_texts_have_the_same_keys_and_fall_back_to_english():
    assert TEXTS["uk"].keys() == TEXTS["en"].keys()
    assert text("error", "de") == text("error", None) == TEXTS["en"]["error"]
    assert text("error", "uk") == TEXTS["uk"]["error"]


def decode_error():
    return ClientDecodeError("Failed to decode object", ValueError("not json"), "<html>502</html>")


async def work_through(worker, store):
    task = asyncio.create_task(worker.run())
    try:
        async with asyncio.timeout(5):
            while await store.pending():
                await asyncio.sleep(0.01)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("error", [decode_error(), RuntimeError("unexpected")], ids=["decode", "other"])
async def test_a_recording_whose_waiting_mark_failed_is_queued_once(database, error):
    bot = FakeBot(reaction_errors={WAITING: error})
    worker, _, _, store = make_worker(database, bot=bot)

    with suppress(RuntimeError):
        await worker.submit(make_job())
    await worker.submit(make_job())

    assert len(await store.pending()) == 1
    await work_through(worker, store)
    assert [sent["text"] for sent in bot.messages] == ["hello there"]


async def test_a_failed_done_mark_leaves_only_the_transcript(database):
    bot = FakeBot(reaction_errors={DONE: decode_error()})
    worker, _, _, store = make_worker(database, bot=bot)
    job = await store.add(make_job())

    await worker.process(job)

    assert [sent["text"] for sent in bot.messages] == ["hello there"]
    assert bot.emojis == [WORKING, DONE]
    assert await store.pending() == []


async def test_failed_marks_do_not_keep_a_failed_job(database):
    bot = FakeBot(reaction_errors={WORKING: decode_error(), FAILED: decode_error()})
    worker, _, _, store = make_worker(database, bot=bot, engine=FakeEngine(RuntimeError("boom")))
    job = await store.add(make_job())

    await worker.process(job)

    assert [sent["text"] for sent in bot.messages] == [text("error", "en")]
    assert await store.pending() == []


async def test_a_failed_mark_does_not_stop_the_start(database):
    worker, _, _, store = make_worker(database, bot=FakeBot(reaction_errors=every_reaction(decode_error())))
    await store.add(make_job(attempts=2))
    await store.add(make_job(message_id=8))

    assert await worker.resume() == 1
