from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from tests.fakes import SENT_AT, FakeMessage, make_document, make_media
from timbre.chat.incoming import Media, job_for, language_of, media_of, refusal
from timbre.settings.model import ChatSettings

MB = 1024 * 1024


@pytest.mark.parametrize("kind", ["voice", "video_note", "audio", "video"])
def test_each_kind_of_media_is_recognised(kind):
    message = FakeMessage(**{kind: make_media("some-file", duration=33, size=44)})

    assert media_of(message) == Media("some-file", kind, 33, 44)


@pytest.mark.parametrize("mime_type", ["audio/x-m4a", "video/quicktime"])
def test_audio_document_counts_as_media(mime_type):
    message = FakeMessage(document=make_document(mime_type, size=44))

    assert media_of(message) == Media("doc-file", "document", None, 44)


@pytest.mark.parametrize("mime_type", ["application/pdf", None])
def test_pdf_is_not_media(mime_type):
    assert media_of(FakeMessage(document=make_document(mime_type))) is None


@pytest.mark.parametrize("mime_type", ["application/octet-stream", "application/ogg"])
@pytest.mark.parametrize(
    "suffix",
    ["m4a", "mp3", "ogg", "oga", "opus", "wav", "flac", "aac", "mp4", "mov", "webm", "mkv", "M4A"],
)
def test_generic_document_with_a_media_suffix_counts_as_media(mime_type, suffix):
    document = make_document(mime_type, size=44, name=f"talk.{suffix}")

    assert media_of(FakeMessage(document=document)) == Media("doc-file", "document", None, 44)


@pytest.mark.parametrize(
    ("mime_type", "name"),
    [
        ("application/octet-stream", "setup.exe"),
        ("application/octet-stream", "mp3"),
        ("application/octet-stream", None),
        ("application/pdf", "talk.mp3"),
        (None, "talk.mp3"),
    ],
)
def test_other_documents_are_not_media(mime_type, name):
    assert media_of(FakeMessage(document=make_document(mime_type, name=name))) is None


def test_animation_with_a_media_suffix_is_not_media():
    document = make_document("application/octet-stream", name="clip.mp4")

    assert media_of(FakeMessage(animation=make_media(), document=document)) is None


def test_animation_is_not_media():
    message = FakeMessage(animation=make_media(), document=make_document("video/mp4"))

    assert media_of(message) is None


def test_message_without_attachments_is_not_media():
    assert media_of(FakeMessage()) is None


@pytest.mark.parametrize(
    ("duration", "size", "reason"),
    [
        (1800, 1, None),
        (1801, 1, "too_long"),
        (60, 20 * MB, None),
        (60, 20 * MB + 1, "too_big"),
        (None, None, None),
    ],
)
def test_refusal(duration, size, reason):
    assert refusal(Media("file", "audio", duration, size)) == reason


def test_language_is_unknown_without_a_sender():
    message = FakeMessage()
    message.from_user = None

    assert language_of(message) is None


def test_job_takes_the_recording_from_the_target():
    target = FakeMessage("supergroup", message_id=42, chat_id=-5)
    settings = ChatSettings(timestamps=True)

    job = job_for(target, Media("some-file", "video_note", 9, 1), settings, "uk")

    assert (job.chat_id, job.message_id, job.file_id) == (-5, 42, "some-file")
    assert (job.kind, job.duration, job.private) == ("video_note", 9, False)
    assert (job.lang, job.recorded_at, job.settings) == ("uk", SENT_AT, settings)


def test_forwarded_recording_keeps_the_time_it_was_sent_first():
    first_sent = datetime(2026, 12, 15, 9, 30, tzinfo=UTC)
    target = FakeMessage(forward_origin=SimpleNamespace(date=first_sent))

    job = job_for(target, Media("some-file", "voice", 9, 1), ChatSettings(), "uk")

    assert job.recorded_at == first_sent
