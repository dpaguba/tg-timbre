import asyncio
import logging
from contextlib import suppress
from dataclasses import replace

import pytest
from aiogram.exceptions import ClientDecodeError, TelegramBadRequest, TelegramForbiddenError
from aiogram.methods import SendMessage

from tests.fakes import FakeBot, FakeEngine, every_reaction, make_job, make_transcript
from timbre.chat.outcome import Sent
from timbre.chat.pipeline import Pipeline
from timbre.chat.worker import Worker
from timbre.jobs.store import JobStore
from timbre.texts import text

WAITING = "\U0001f440"
WORKING = "\u270d"
DONE = "\U0001f44d"
FAILED = "\U0001f937"


def make_worker(database, bot=None, engine=None, pipeline=None):
    bot = bot or FakeBot()
    engine = engine or FakeEngine()
    pipeline = pipeline or Pipeline(bot, engine, ("tiny", "small"), database.parent / "work")
    store = JobStore(database)
    return Worker(bot, pipeline, store), bot, engine, store


def decode_error():
    return ClientDecodeError("Failed to decode object", ValueError("not json"), "<html>502</html>")


async def run_until(worker, finished):
    task = asyncio.create_task(worker.run())
    try:
        async with asyncio.timeout(5):
            while not await finished():
                await asyncio.sleep(0.01)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def work_through(worker, store):
    async def empty():
        return await store.pending() == []

    await run_until(worker, empty)


async def test_reactions_go_working_then_done(database):
    worker, bot, _, store = make_worker(database)
    job = await store.add(make_job())

    await worker.process(job)

    assert bot.reactions == [(100, 7, WORKING), (100, 7, DONE)]
    assert await store.pending() == []


@pytest.mark.parametrize(("private", "replies"), [(True, [text("error", "en")]), (False, [])])
async def test_failure_gets_a_shrug_and_only_a_private_chat_is_told(database, private, replies):
    worker, bot, _, store = make_worker(database, engine=FakeEngine(RuntimeError("boom")))
    job = await store.add(make_job(private=private))

    await worker.process(job)

    assert bot.emojis == [WORKING, FAILED]
    assert [sent["text"] for sent in bot.messages] == replies
    assert await store.pending() == []


async def test_submit_marks_the_message_as_waiting_and_stores_it(database):
    worker, bot, engine, store = make_worker(database)

    await worker.submit(make_job())

    assert bot.emojis == [WAITING]
    [stored] = await store.pending()
    assert stored.message_id == 7
    assert engine.calls == []


async def test_resumed_jobs_are_answered_in_the_order_they_came(database):
    engine = FakeEngine(make_transcript("first"), make_transcript("second"))
    worker, bot, _, store = make_worker(database, engine=engine)
    await store.add(make_job())
    await store.add(make_job(message_id=8))

    assert await worker.resume() == 2
    await work_through(worker, store)

    assert [(sent["reply_parameters"].message_id, sent["text"]) for sent in bot.messages] == [
        (7, "first"),
        (8, "second"),
    ]
    assert await store.pending() == []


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
    class ResubmittingPipeline:
        async def handle(self, job):
            await worker.submit(make_job())
            return Sent()

    worker, bot, _, store = make_worker(database, pipeline=ResubmittingPipeline())
    await worker.submit(make_job())
    [job] = await store.pending()

    await worker.process(job)

    assert bot.emojis == [WAITING, DONE]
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


async def test_attempt_is_stored_before_the_work_starts(database):
    seen = []

    class PeekingPipeline:
        async def handle(self, job):
            seen.extend(stored.attempts for stored in await store.pending())
            return Sent()

    worker, _, _, store = make_worker(database, pipeline=PeekingPipeline())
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


async def test_run_works_through_the_queue_in_order_after_a_failure(database):
    engine = FakeEngine(RuntimeError("boom"), make_transcript("second"))
    worker, bot, _, store = make_worker(database, engine=engine)
    await worker.submit(make_job())
    await worker.submit(make_job(message_id=8))

    await work_through(worker, store)

    assert [sent["text"] for sent in bot.messages] == [text("error", "en"), "second"]


async def test_run_survives_a_job_that_escapes_the_pipeline(database):
    class ExplodingPipeline:
        async def handle(self, job):
            if job.message_id == 7:
                raise OSError("database is locked")
            return Sent()

    worker, bot, _, store = make_worker(database, pipeline=ExplodingPipeline())
    await worker.submit(make_job())
    await worker.submit(make_job(message_id=8))

    async def only_the_first_is_left():
        return [job.message_id for job in await store.pending()] == [7]

    await run_until(worker, only_the_first_is_left)

    assert bot.reactions[-1] == (100, 8, DONE)


async def test_interrupted_job_stays_stored_for_the_next_start(database):
    bot = FakeBot(download_error=asyncio.CancelledError())
    worker, _, _, store = make_worker(database, bot=bot)
    job = await store.add(make_job())

    with pytest.raises(asyncio.CancelledError):
        await worker.process(job)

    assert await store.pending() == [replace(job, attempts=1)]
    assert list((database.parent / "work").iterdir()) == []


async def test_failed_error_reply_still_finishes_the_job(database):
    error = TelegramForbiddenError(SendMessage(chat_id=1, text="x"), "Forbidden: bot was blocked")
    worker, bot, _, store = make_worker(database, bot=FakeBot(send_error=error))
    job = await store.add(make_job())

    await worker.process(job)

    assert await store.pending() == []
    assert bot.emojis == [WORKING, FAILED]


async def test_job_for_a_chat_that_blocked_the_bot_ends_quietly(database):
    error = TelegramForbiddenError(SendMessage(chat_id=1, text="x"), "Forbidden: bot was blocked by the user")
    worker, bot, engine, store = make_worker(database, bot=FakeBot(reaction_errors=every_reaction(error)))
    job = await store.add(make_job())

    await worker.process(job)

    assert bot.emojis == [WORKING]
    assert bot.messages == []
    assert engine.calls == []
    assert await store.pending() == []


async def test_deleted_recording_in_a_group_ends_the_job_quietly(database):
    error = TelegramBadRequest(
        SendMessage(chat_id=1, text="x"), "Bad Request: message to be replied not found"
    )
    worker, bot, _, store = make_worker(database, bot=FakeBot(send_error=error))
    job = await store.add(make_job(private=False))

    await worker.process(job)

    assert bot.emojis == [WORKING]
    assert await store.pending() == []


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
