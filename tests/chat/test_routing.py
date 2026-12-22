from datetime import UTC, datetime

import pytest
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import Audio, Chat, Message, User, Voice

from tests.fakes import FakeBot, FakeWorker
from timbre.chat import router
from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore
from timbre.texts import text


class RoutingBot(FakeBot):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list = []

    async def me(self) -> User:
        return User(id=1, is_bot=True, first_name="Timbre", username="GetTimbreBot")

    async def usernames(self) -> set[str]:
        return {"gettimbrebot"}

    async def __call__(self, method, request_timeout=None):
        self.sent.append(method)


VOICE = Voice(file_id="voice-file", file_unique_id="v", duration=3)
AUDIO = Audio(file_id="audio-file", file_unique_id="a", duration=3)


def make_message(bot: RoutingBot, chat_type: str, **fields) -> Message:
    return Message(
        message_id=fields.pop("message_id", 7),
        date=datetime(2026, 12, 22, 13, 5, tzinfo=UTC),
        chat=Chat(id=100, type=chat_type),
        from_user=User(id=2, is_bot=False, first_name="Friend", language_code="en"),
        **fields,
    ).as_(bot)


async def route(tmp_path, message: Message, auto: bool = False):
    store, worker = SettingsStore(tmp_path / "timbre.db"), FakeWorker()
    await store.save(100, ChatSettings(auto=auto))
    result = await router.propagate_event(
        "message", message, bot=message.bot, worker=worker, settings_store=store
    )
    return result, worker


@pytest.mark.parametrize("command", ["/text", "/text@GetTimbreBot"])
@pytest.mark.parametrize("auto", [False, True])
async def test_text_command_reaches_the_replied_recording(tmp_path, command, auto):
    bot = RoutingBot()
    target = make_message(bot, "group", message_id=42, audio=AUDIO)

    _, worker = await route(tmp_path, make_message(bot, "group", text=command, reply_to_message=target), auto)

    assert [job.message_id for job in worker.jobs] == [42]


@pytest.mark.parametrize(("field", "queued"), [({"voice": VOICE}, 1), ({"audio": AUDIO}, 0)])
async def test_automatic_mode_leaves_audio_files_alone(tmp_path, field, queued):
    bot = RoutingBot()

    _, worker = await route(tmp_path, make_message(bot, "supergroup", **field), auto=True)

    assert len(worker.jobs) == queued
    assert bot.sent == []


async def test_group_migration_reaches_the_settings_copy(tmp_path):
    message = make_message(RoutingBot(), "group", migrate_to_chat_id=-1001)

    await route(tmp_path, message, auto=True)

    assert await SettingsStore(tmp_path / "timbre.db").get(-1001) == ChatSettings(auto=True)


async def test_private_audio_is_queued(tmp_path):
    _, worker = await route(tmp_path, make_message(RoutingBot(), "private", audio=AUDIO))

    assert [job.file_id for job in worker.jobs] == ["audio-file"]


async def test_private_plain_text_is_answered_with_a_hint(tmp_path):
    bot = RoutingBot()

    await route(tmp_path, make_message(bot, "private", text="hi"))

    assert [method.text for method in bot.sent] == [text("send_voice", "en")]


@pytest.mark.parametrize("command", ["/text", "/text@GetTimbreBot"])
async def test_private_text_command_is_answered_with_a_hint(tmp_path, command):
    bot = RoutingBot()

    _, worker = await route(tmp_path, make_message(bot, "private", text=command))

    assert worker.jobs == []
    assert [method.text for method in bot.sent] == [text("send_voice", "en")]


@pytest.mark.parametrize(
    ("chat_type", "body"),
    [("group", "/start"), ("group", "hi")],
)
async def test_other_messages_are_left_for_later_handlers(tmp_path, chat_type, body):
    bot = RoutingBot()

    result, worker = await route(tmp_path, make_message(bot, chat_type, text=body))

    assert result is UNHANDLED
    assert worker.jobs == []
    assert bot.sent == []
