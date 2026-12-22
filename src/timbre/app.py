import asyncio
import logging
import shutil
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramRetryAfter
from aiogram.types import User
from dotenv import load_dotenv

from timbre import storage
from timbre.chat import router
from timbre.chat.worker import Worker
from timbre.config import ConfigError, Settings
from timbre.jobs.store import JobStore
from timbre.profile import sync_profile
from timbre.settings.store import SettingsStore
from timbre.transcribe.engine import WhisperEngine, whisper_loader

log = logging.getLogger("timbre")


def delete_contents(folder: Path) -> None:
    if not folder.is_dir():
        return
    for entry in folder.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


async def wait_for_telegram(bot: Bot) -> User:
    while True:
        try:
            return await bot.get_me()
        except TelegramRetryAfter as flood:
            log.warning("Telegram asks to wait %ss before starting", flood.retry_after)
            await asyncio.sleep(flood.retry_after)


async def run(settings: Settings) -> None:
    bot = Bot(settings.token)
    database = settings.data_dir / "timbre.db"
    workdir = settings.data_dir / "work"
    engine = WhisperEngine(
        whisper_loader(settings.model_dir, settings.device, settings.compute_type, settings.cpu_threads)
    )
    worker = Worker(bot, engine, JobStore(database), settings.allowed_models, workdir=workdir)
    dispatcher = Dispatcher(
        worker=worker,
        settings_store=SettingsStore(database),
        allowed_models=settings.allowed_models,
    )
    dispatcher.include_router(router)
    try:
        delete_contents(workdir)
        storage.init(database)
        me = await wait_for_telegram(bot)
        await sync_profile(bot)
        log.info("running as @%s with models %s", me.username, ", ".join(settings.allowed_models))
        log.info("resumed %d jobs", await worker.resume())
        processing = asyncio.create_task(worker.run())
        try:
            await dispatcher.start_polling(bot)
        finally:
            processing.cancel()
            await asyncio.gather(processing, return_exceptions=True)
    finally:
        await bot.session.close()


def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.from_env()
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    asyncio.run(run(settings))
