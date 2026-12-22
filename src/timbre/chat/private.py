from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message

from timbre.chat.incoming import IN_PRIVATE, job_for, language_of, media_of, refusal
from timbre.chat.worker import Worker
from timbre.settings.store import SettingsStore
from timbre.texts import text

COVER = Path(__file__).resolve().parent.parent / "assets" / "cover.png"

router = Router(name="private")
router.message.filter(IN_PRIVATE)


@router.message(CommandStart())
async def on_start(message: Message) -> None:
    await message.answer_photo(FSInputFile(COVER), caption=text("start", language_of(message)))


@router.message(F.voice | F.video_note | F.audio | F.video | F.document)
async def on_private_media(message: Message, worker: Worker, settings_store: SettingsStore) -> None:
    language = language_of(message)
    media = media_of(message)
    if media is None:
        await message.reply(text("send_voice", language))
        return
    if reason := refusal(media):
        await message.reply(text(reason, language))
        return
    settings = await settings_store.get(message.chat.id)
    await worker.submit(job_for(message, media, settings, language))


@router.message(Command("text"))
@router.message(F.text & ~F.text.startswith("/"))
async def on_private_text(message: Message) -> None:
    await message.reply(text("send_voice", language_of(message)))
