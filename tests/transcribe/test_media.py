import wave

from timbre.transcribe.media import probe_duration


def test_probe_reads_wav_duration(tmp_path):
    path = tmp_path / "silence.wav"
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(bytes(2 * 16000 * 2))

    assert abs(probe_duration(path) - 2.0) < 0.05


def test_probe_of_garbage_is_zero(tmp_path):
    path = tmp_path / "garbage.ogg"
    path.write_bytes(b"not audio")

    assert probe_duration(path) == 0.0


def test_probe_of_missing_file_is_zero(tmp_path):
    assert probe_duration(tmp_path / "missing.ogg") == 0.0
