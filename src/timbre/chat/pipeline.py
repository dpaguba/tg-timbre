import asyncio
import logging
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

from timbre.chat.limits import DOWNLOAD_TIMEOUT, MAX_DURATION
from timbre.chat.outcome import Failed, Gone, Outcome, Refused, Sent
from timbre.chat.outgoing import WORKING, is_reply_target_gone, react, reply_transcript
from timbre.jobs.job import Job
from timbre.transcribe.engine import Engine, TooLong
from timbre.transcribe.languages import pick_model
from timbre.transcribe.media import audio_length
from timbre.transcribe.transcript import Transcript

log = logging.getLogger(__name__)


class Refusal(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Pipeline:
    def __init__(self, bot: Bot, engine: Engine, allowed_models: Sequence[str], workdir: Path) -> None:
        self._bot = bot
        self._engine = engine
        self._allowed_models = allowed_models
        self._workdir = workdir

    async def handle(self, job: Job) -> Outcome:
        if not await react(self._bot, job.chat_id, job.message_id, WORKING):
            return _unreachable(job)
        started = time.monotonic()
        model = pick_model(job.settings.model, self._allowed_models)
        seconds: float | None = job.duration
        try:
            with self._folder() as folder:
                path = await self._download(job, folder)
                seconds = await asyncio.to_thread(audio_length, path)
                _refuse_unusable(seconds)
                transcript = await self._transcribe(job, model, path)
                await reply_transcript(self._bot, job, transcript, folder)
            outcome: Outcome = Sent()
        except Refusal as refusal:
            outcome = Refused(refusal.reason)
        except Exception as error:
            outcome = _failure(job, error)
        if not isinstance(outcome, Gone):
            _log_spent(job, model, seconds, time.monotonic() - started)
        return outcome

    @contextmanager
    def _folder(self) -> Iterator[Path]:
        self._workdir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=self._workdir, ignore_cleanup_errors=True) as folder:
            yield Path(folder)

    async def _download(self, job: Job, folder: Path) -> Path:
        path = folder / "media"
        try:
            await self._bot.download(job.file_id, destination=path, timeout=DOWNLOAD_TIMEOUT)
        except TelegramBadRequest as error:
            if "too big" not in error.message.lower():
                raise
            raise Refusal("too_big") from error
        return path

    async def _transcribe(self, job: Job, model: str, path: Path) -> Transcript:
        try:
            transcript = await asyncio.to_thread(
                self._engine.transcribe, path, model, job.settings.languages, MAX_DURATION
            )
        except TooLong as error:
            raise Refusal("too_long") from error
        if transcript.empty:
            raise Refusal("no_speech")
        return transcript


def _refuse_unusable(seconds: float | None) -> None:
    if seconds is None:
        raise Refusal("no_audio")
    if seconds > MAX_DURATION:
        raise Refusal("too_long")


def _unreachable(job: Job) -> Outcome:
    log.info("chat=%s message=%s dropped: the bot can no longer write there", job.chat_id, job.message_id)
    return Gone()


def _failure(job: Job, error: Exception) -> Outcome:
    if not job.private and is_reply_target_gone(error):
        log.info("chat=%s message=%s was deleted before the reply", job.chat_id, job.message_id)
        return Gone()
    log.error("job %s failed", job.id, exc_info=error)
    return Failed()


def _log_spent(job: Job, model: str, seconds: float | None, spent: float) -> None:
    audio = "unknown" if seconds is None else f"{seconds:.0f}s"
    log.info("chat=%s model=%s audio=%s spent=%.1fs", job.chat_id, model, audio, spent)
