import shutil
import subprocess

import pytest

from timbre.transcribe.engine import WhisperEngine, whisper_loader


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("say") is None, reason="needs the macOS say command")
def test_transcribes_synthesised_speech(tmp_path):
    speech = tmp_path / "hello.aiff"
    subprocess.run(["say", "-o", str(speech), "Hello world"], check=True)
    engine = WhisperEngine(whisper_loader(None, "auto", "int8", 0))

    transcript = engine.transcribe(speech, "tiny", (), 1800)

    assert "hello" in transcript.text.lower()
