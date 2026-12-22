from pathlib import Path

import av
import av.error
from av.audio.stream import AudioStream
from av.container import InputContainer

UNREADABLE = (av.error.FFmpegError, ValueError, OSError)


def audio_length(path: Path) -> float | None:
    try:
        with av.open(str(path)) as container:
            if not container.streams.audio:
                return None
            return _length(container, container.streams.audio[0])
    except UNREADABLE:
        return None


def _length(container: InputContainer, stream: AudioStream) -> float:
    if container.duration is not None:
        return container.duration / av.time_base
    if stream.duration and stream.time_base:
        return float(stream.duration * stream.time_base)
    return _demuxed_length(container, stream)


def _demuxed_length(container: InputContainer, stream: AudioStream) -> float:
    end = 0
    for packet in container.demux(stream):
        if packet.pts is not None:
            end = packet.pts + (packet.duration or 0)
    return float(end * stream.time_base) if stream.time_base else 0.0
