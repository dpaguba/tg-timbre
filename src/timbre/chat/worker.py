import asyncio
import logging
from dataclasses import replace

from aiogram import Bot

from timbre.chat.outcome import Failed, Outcome, feedback
from timbre.chat.outgoing import WAITING, react, reply_text
from timbre.chat.pipeline import Pipeline
from timbre.jobs.job import Job
from timbre.jobs.store import JobStore

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2


class Worker:
    def __init__(self, bot: Bot, pipeline: Pipeline, jobs: JobStore) -> None:
        self._bot = bot
        self._pipeline = pipeline
        self._jobs = jobs
        self._queue: asyncio.Queue[Job] = asyncio.Queue()
        self._accepted: set[tuple[int, int]] = set()

    async def submit(self, job: Job) -> None:
        if _key(job) in self._accepted:
            return
        self._accepted.add(_key(job))
        try:
            stored = await self._jobs.add(job)
        except BaseException:
            self._accepted.discard(_key(job))
            raise
        try:
            await react(self._bot, stored.chat_id, stored.message_id, WAITING)
        finally:
            self._queue.put_nowait(stored)

    async def resume(self) -> int:
        resumed = 0
        for job in await self._jobs.pending():
            if job.attempts >= MAX_ATTEMPTS:
                await self._drop(job)
                continue
            self._accepted.add(_key(job))
            self._queue.put_nowait(job)
            resumed += 1
        return resumed

    async def run(self) -> None:
        while True:
            job = await self._queue.get()
            try:
                await self.process(job)
            except Exception:
                log.exception("job %s was not finished", job.id)

    async def process(self, job: Job) -> None:
        try:
            await self._jobs.update(replace(job, attempts=job.attempts + 1))
            outcome = await self._pipeline.handle(job)
            await self._report(job, outcome)
            await self._jobs.remove(job.id)
        finally:
            self._accepted.discard(_key(job))

    async def _drop(self, job: Job) -> None:
        await self._report(job, Failed())
        await self._jobs.remove(job.id)
        log.warning("job %s dropped after %d unfinished attempts", job.id, job.attempts)

    async def _report(self, job: Job, outcome: Outcome) -> None:
        reaction, message = feedback(outcome, job)
        if reaction:
            await react(self._bot, job.chat_id, job.message_id, reaction)
        if message:
            await self._explain(job, message)

    async def _explain(self, job: Job, message: str) -> None:
        try:
            await reply_text(self._bot, job, message)
        except Exception:
            log.exception("job %s: could not explain the failure", job.id)


def _key(job: Job) -> tuple[int, int]:
    return job.chat_id, job.message_id
