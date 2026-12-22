import pytest

from tests.fakes import FakeMessage, FakeWorker, make_document, make_media
from timbre.chat.private import on_private_media, on_private_text, on_start
from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore
from timbre.texts import text


def make_store(tmp_path) -> SettingsStore:
    return SettingsStore(tmp_path / "timbre.db")


async def test_start_sends_the_cover_with_the_welcome_text():
    message = FakeMessage()

    await on_start(message)

    [(name, args, kwargs)] = message.calls
    assert name == "answer_photo"
    assert args[0].path.name == "cover.png"
    assert args[0].path.is_file()
    assert kwargs["caption"] == text("start", "en")


async def test_private_voice_is_submitted_with_chat_settings(tmp_path):
    store, worker = make_store(tmp_path), FakeWorker()
    settings = ChatSettings(languages=("uk",), timestamps=True)
    await store.save(100, settings)
    message = FakeMessage(voice=make_media())

    await on_private_media(message, worker, store)

    [job] = worker.jobs
    assert (job.chat_id, job.message_id, job.private, job.lang) == (100, 7, True, "en")
    assert job.settings == settings
    assert message.calls == []


async def test_private_text_gets_a_hint():
    message = FakeMessage(language="uk")

    await on_private_text(message)

    assert message.replies() == [text("send_voice", "uk")]


@pytest.mark.parametrize(
    ("media", "key"),
    [(make_media(duration=1801), "too_long"), (make_media(size=20 * 1024 * 1024 + 1), "too_big")],
)
async def test_private_too_long_is_refused_without_queueing(tmp_path, media, key):
    worker = FakeWorker()
    message = FakeMessage(audio=media)

    await on_private_media(message, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.replies() == [text(key, "en")]


async def test_private_pdf_gets_a_hint(tmp_path):
    worker = FakeWorker()
    message = FakeMessage(document=make_document("application/pdf"))

    await on_private_media(message, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.replies() == [text("send_voice", "en")]


async def test_private_gif_gets_a_hint(tmp_path):
    worker = FakeWorker()
    message = FakeMessage(animation=make_media(), document=make_document("video/mp4"))

    await on_private_media(message, worker, make_store(tmp_path))

    assert worker.jobs == []
    assert message.replies() == [text("send_voice", "en")]
