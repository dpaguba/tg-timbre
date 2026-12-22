import wave

from faster_whisper.audio import decode_audio

SAMPLE_RATE = 16000


def test_faster_whisper_can_decode_audio_with_the_installed_pyav(tmp_path):
    path = tmp_path / "silence.wav"
    with wave.open(str(path), "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(SAMPLE_RATE)
        recording.writeframes(bytes(2 * SAMPLE_RATE))
    assert abs(len(decode_audio(str(path))) - SAMPLE_RATE) <= SAMPLE_RATE // 100
