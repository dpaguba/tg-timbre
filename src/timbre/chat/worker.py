import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

from timbre.chat.limits import DOWNLOAD_TIMEOUT, MAX_DURATION, MAX_MESSAGE
from timbre.chat.outgoing import (
    DONE,
    FAILED,
    WAITING,
    WORKING,
    is_reply_target_gone,
    react,
    reply_file,
    reply_text,
)
from timbre.export.files import write_file
from timbre.export.message import as_message
from timbre.jobs.job import Job
from timbre.jobs.store import JobStore
from timbre.texts import text
from timbre.transcribe.engine import Engine
from timbre.transcribe.languages import pick_model
from timbre.transcribe.media import probe_duration

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2


class Refusal(Exception):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class Worker:
    def __init__(
        self,
        bot: Bot,
        engine: Engine,
        jobs: JobStore,
        allowed_models: Sequence[str],
        workdir: Path,
    ) -> None:
        self._bot = bot
        self._engine = engine
        self._jobs = jobs
        self._allowed_models = allowed_models
        self._workdir = workdir
        self._queue: asyncio.Queue[Job] = asyncio.Queue()
        self._accepted: set[tuple[int, int]] = set()

    async def submit(self, job: Job) -> None:
        key = (job.chat_id, job.message_id)
        if key in self._accepted:
            return
        self._accepted.add(key)
        try:
            stored = await self._jobs.add(job)
        except BaseException:
            self._accepted.discard(key)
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
            self._accepted.add((job.chat_id, job.message_id))
            self._queue.put_nowait(job)
            resumed += 1
        return resumed

    async def _drop(self, job: Job) -> None:
        await self._fail(job, "error")
        await self._jobs.remove(job.id)
        log.warning("job %s dropped after %d unfinished attempts", job.id, job.attempts)

    async def run(self) -> None:
        while True:
            job = await self._queue.get()
            try:
                await self.process(job)
            except Exception:
                log.exception("job %s was not finished", job.id)

    async def process(self, job: Job) -> None:
        try:
            await self._process(job)
        finally:
            self._accepted.discard((job.chat_id, job.message_id))

    async def _process(self, job: Job) -> None:
        started = time.monotonic()
        model = pick_model(job.settings.model, self._allowed_models)
        duration: float | None = job.duration
        try:
            await self._jobs.update(replace(job, attempts=job.attempts + 1))
            await react(self._bot, job.chat_id, job.message_id, WORKING)
            self._workdir.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=self._workdir, ignore_cleanup_errors=True) as folder:
                path = await self._download(job, Path(folder))
                if duration is None:
                    duration = await asyncio.to_thread(probe_duration, path)
                    if duration > MAX_DURATION:
                        raise Refusal("too_long")
                await self._answer(job, model, path)
        except Refusal as refusal:
            await self._fail(job, refusal.key)
        except Exception as error:
            if not job.private and is_reply_target_gone(error):
                await self._jobs.remove(job.id)
                log.info("chat=%s message=%s was deleted before the reply", job.chat_id, job.message_id)
                return
            log.exception("job %s failed", job.id)
            await self._fail(job, "error")
        else:
            await react(self._bot, job.chat_id, job.message_id, DONE)
        await self._jobs.remove(job.id)
        log.info(
            "chat=%s model=%s audio=%s spent=%.1fs",
            job.chat_id,
            model,
            "unknown" if duration is None else f"{duration:.0f}s",
            time.monotonic() - started,
        )

    async def _download(self, job: Job, folder: Path) -> Path:
        path = folder / "media"
        try:
            await self._bot.download(job.file_id, destination=path, timeout=DOWNLOAD_TIMEOUT)
        except TelegramBadRequest as error:
            if "too big" not in error.message.lower():
                raise
            raise Refusal("too_big") from error
        return path

    async def _answer(self, job: Job, model: str, path: Path) -> None:
        transcript = await asyncio.to_thread(self._engine.transcribe, path, model, job.settings.languages)
        if transcript.empty:
            raise Refusal("no_speech")
        message = as_message(transcript, job.settings.timestamps)
        if len(message) <= MAX_MESSAGE:
            await reply_text(self._bot, job, message)
            return
        document = write_file(
            transcript,
            job.settings.file_format,
            job.settings.timestamps,
            job.recorded_at,
            path.parent,
        )
        caption = text("file_caption", job.lang)
        await reply_file(self._bot, job, document, caption)

    async def _fail(self, job: Job, key: str) -> None:
        await react(self._bot, job.chat_id, job.message_id, FAILED)
        if not job.private:
            return
        try:
            await reply_text(self._bot, job, text(key, job.lang))
        except Exception:
            log.exception("job %s: could not explain the failure", job.id)
