from timbre.export.clock import clock
from timbre.transcribe.transcript import Transcript


def stamped_segments(transcript: Transcript) -> list[tuple[str, str]]:
    return [
        (clock(segment.start), stripped)
        for segment in transcript.segments
        if (stripped := segment.text.strip())
    ]


def as_message(transcript: Transcript, timestamps: bool) -> str:
    if not timestamps:
        return transcript.text
    return "\n".join(f"[{stamp}] {text}" for stamp, text in stamped_segments(transcript))
