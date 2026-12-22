import io
import wave

import av
import numpy as np
import pytest

from timbre.transcribe.media import audio_length

RATE = 48000


class Pipe(io.RawIOBase):
    def __init__(self, target) -> None:
        self.target = target

    def writable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def write(self, data) -> int:
        self.target.write(bytes(data))
        return len(data)


def write_live_webm(path, seconds):
    with path.open("wb") as raw, av.open(Pipe(raw), "w", format="webm") as container:
        stream = container.add_stream("libopus", rate=RATE)
        stream.layout = "mono"
        samples = np.zeros((1, RATE * seconds), dtype=np.float32)
        for start in range(0, RATE * seconds, 960):
            frame = av.AudioFrame.from_ndarray(samples[:, start : start + 960], format="flt", layout="mono")
            frame.sample_rate = RATE
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


def write_silent_video(path):
    with av.open(str(path), "w") as container:
        stream = container.add_stream("mpeg4", rate=10)
        stream.width, stream.height, stream.pix_fmt = 64, 64, "yuv420p"
        for _ in range(20):
            frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


def test_wav_length_is_read(tmp_path):
    path = tmp_path / "silence.wav"
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(bytes(2 * 16000 * 2))

    assert audio_length(path) == pytest.approx(2.0, abs=0.05)


def test_browser_recording_without_a_duration_is_measured_from_its_packets(tmp_path):
    path = tmp_path / "live.webm"
    write_live_webm(path, 3)
    with av.open(str(path)) as container:
        assert (container.duration, container.streams.audio[0].duration) == (None, None)

    assert audio_length(path) == pytest.approx(3.0, abs=0.05)


def test_video_without_sound_has_no_audio(tmp_path):
    path = tmp_path / "screen.mp4"
    write_silent_video(path)

    assert audio_length(path) is None


def test_garbage_has_no_audio(tmp_path):
    path = tmp_path / "garbage.ogg"
    path.write_bytes(b"not audio")

    assert audio_length(path) is None


def test_missing_file_has_no_audio(tmp_path):
    assert audio_length(tmp_path / "missing.ogg") is None
