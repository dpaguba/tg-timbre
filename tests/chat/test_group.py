import pytest

from tests.fakes import FakeBot, FakeMessage, FakeWorker, make_document, make_media
from timbre.chat.group import on_group_migration, on_group_recording, on_text_command
from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore
from timbre.texts import text

FAILED = "\U0001f937"


def make_store(tmp_path) -> SettingsStore:
    return SettingsStore(tmp_path / "timbre.db")


async def automatic_store(tmp_path) -> SettingsStore:
    store = make_store(tmp_path)
    await store.save(100, ChatSettings(auto=True))
    return store


def command(target: FakeMessage | None, language: str = "en") -> FakeMessage:
    return FakeMessage("group", message_id=50, language=language, reply_to_message=target)


async def test_group_voice_is_ignored_in_on_request_mode(tmp_path):
    worker = FakeWorker()
    message = FakeMessage("group", voice=make_media())

    await on_group_recording(message, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.calls == []


async def test_text_command_transcribes_the_replied_message(tmp_path):
    worker, bot = FakeWorker(), FakeBot()
    target = FakeMessage("group", message_id=42, language="en", audio=make_media("song"))
    message = command(target, language="uk")

    await on_text_command(message, bot, worker, make_store(tmp_path))

    [job] = worker.jobs
    assert (job.chat_id, job.message_id, job.file_id) == (100, 42, "song")
    assert (job.lang, job.private, job.recorded_at) == ("uk", False, target.date)
    assert message.calls == []
    assert bot.reactions == []


@pytest.mark.parametrize(
    "target",
    [None, FakeMessage("group"), FakeMessage("group", document=make_document("application/pdf"))],
    ids=["no reply", "text", "pdf"],
)
async def test_text_command_without_media_gets_a_hint(tmp_path, target):
    worker, bot = FakeWorker(), FakeBot()
    message = command(target)

    await on_text_command(message, bot, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.replies() == [text("text_hint", "en")]


@pytest.mark.parametrize("media", [make_media(duration=1801), make_media(size=20 * 1024 * 1024 + 1)])
async def test_text_command_marks_a_refused_recording_without_text(tmp_path, media):
    worker, bot = FakeWorker(), FakeBot()
    target = FakeMessage("group", message_id=42, voice=media)
    message = command(target)

    await on_text_command(message, bot, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.calls == []
    assert target.calls == []
    assert bot.reactions == [(100, 42, FAILED)]


@pytest.mark.parametrize("kind", ["voice", "video_note"])
async def test_automatic_mode_takes_voice_and_video_notes_only(tmp_path, kind):
    store, worker = await automatic_store(tmp_path), FakeWorker()
    message = FakeMessage("supergroup", **{kind: make_media()})

    await on_group_recording(message, worker, store)

    [job] = worker.jobs
    assert (job.kind, job.message_id, job.private) == (kind, 7, False)
    assert message.calls == []


async def test_automatic_mode_skips_long_voice_silently(tmp_path):
    store, worker = await automatic_store(tmp_path), FakeWorker()
    message = FakeMessage("group", voice=make_media(duration=1801))

    await on_group_recording(message, worker, store)

    assert worker.jobs == []
    assert message.calls == []


async def test_supergroup_keeps_the_settings_of_the_group(tmp_path):
    store = make_store(tmp_path)
    settings = ChatSettings(languages=("uk",), file_format="docx", auto=True)
    await store.save(100, settings)
    message = FakeMessage("group", migrate_to_chat_id=-1001)

    await on_group_migration(message, store)

    assert await store.get(-1001) == settings
    assert message.calls == []
