from timbre.export.clock import clock
from timbre.export.message import as_message
from timbre.transcribe.transcript import Segment, Transcript

TRANSCRIPT = Transcript(
    segments=(Segment(0.0, 2.0, " Привіт."), Segment(2.4, 4.0, " Hello")),
    language="uk",
    duration=4.0,
)


def test_clock():
    assert [clock(5), clock(750), clock(3723)] == ["0:05", "12:30", "1:02:03"]


def test_message_without_timestamps_is_plain_text():
    assert as_message(TRANSCRIPT, timestamps=False) == TRANSCRIPT.text


def test_message_with_timestamps_has_one_line_per_segment():
    assert as_message(TRANSCRIPT, timestamps=True) == "[0:00] Привіт.\n[0:02] Hello"


def test_blank_segments_get_no_timestamp_line():
    transcript = Transcript((Segment(0.0, 1.0, " "), Segment(1.0, 2.0, "Так.")), "uk", 2.0)

    assert as_message(transcript, timestamps=True) == "[0:01] Так."
