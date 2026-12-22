from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import Message

from timbre.chat.incoming import IN_GROUP, job_for, language_of, media_of, refusal
from timbre.chat.outgoing import FAILED, react
from timbre.chat.worker import Worker
from timbre.settings.store import SettingsStore
from timbre.texts import text

router = Router(name="group")
router.message.filter(IN_GROUP)


@router.message(Command("text"))
async def on_text_command(message: Message, bot: Bot, worker: Worker, settings_store: SettingsStore) -> None:
    language = language_of(message)
    target = message.reply_to_message
    media = media_of(target) if target else None
    if media is None:
        await message.reply(text("text_hint", language))
        return
    if refusal(media):
        await react(bot, message.chat.id, target.message_id, FAILED)
        return
    settings = await settings_store.get(message.chat.id)
    await worker.submit(job_for(target, media, settings, language))


@router.message(F.migrate_to_chat_id)
async def on_group_migration(message: Message, settings_store: SettingsStore) -> None:
    settings = await settings_store.get(message.chat.id)
    await settings_store.save(message.migrate_to_chat_id, settings)


@router.message(F.voice | F.video_note)
async def on_group_recording(message: Message, worker: Worker, settings_store: SettingsStore) -> None:
    settings = await settings_store.get(message.chat.id)
    media = media_of(message)
    if not settings.auto or media is None or refusal(media):
        return
    await worker.submit(job_for(message, media, settings, language_of(message)))
