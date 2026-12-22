from datetime import UTC, datetime

import pytest
from docx import Document

from timbre.export.files import write_file
from timbre.export.formats import FILE_FORMATS
from timbre.transcribe.transcript import Segment, Transcript

TRANSCRIPT = Transcript(
    segments=(Segment(0.0, 2.0, " Привіт."), Segment(2.4, 4.0, " Hello")),
    language="uk",
    duration=750.0,
)
RECORDED_AT = datetime(2026, 12, 22, 13, 5, tzinfo=UTC)


def read(path):
    if path.suffix == ".docx":
        return "\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)
    return path.read_text(encoding="utf-8")


def test_file_is_named_after_the_original_message(tmp_path):
    path = write_file(TRANSCRIPT, "md", False, RECORDED_AT, tmp_path)

    assert path == tmp_path / "transcript-2026-12-22-1305.md"


@pytest.mark.parametrize("fmt", FILE_FORMATS)
def test_every_format_holds_the_text(tmp_path, fmt):
    content = read(write_file(TRANSCRIPT, fmt, False, RECORDED_AT, tmp_path))

    assert "Привіт. Hello" in content


@pytest.mark.parametrize("fmt", FILE_FORMATS)
def test_every_format_has_a_header(tmp_path, fmt):
    content = read(write_file(TRANSCRIPT, fmt, False, RECORDED_AT, tmp_path))

    assert "2026-12-22 13:05 UTC" in content
    assert "uk" in content
    assert "12:30" in content


@pytest.mark.parametrize("fmt", FILE_FORMATS)
def test_timestamps_appear_in_files_when_asked(tmp_path, fmt):
    plain = read(write_file(TRANSCRIPT, fmt, False, RECORDED_AT, tmp_path))
    stamped = read(write_file(TRANSCRIPT, fmt, True, RECORDED_AT, tmp_path))

    assert "0:02" not in plain
    assert "0:02" in stamped


def test_undetected_language_is_reported_as_unknown(tmp_path):
    transcript = Transcript(TRANSCRIPT.segments, None, 4.0)

    assert "unknown" in read(write_file(transcript, "txt", False, RECORDED_AT, tmp_path))


def test_missing_folder_is_created(tmp_path):
    assert write_file(TRANSCRIPT, "txt", False, RECORDED_AT, tmp_path / "new" / "deeper").is_file()
