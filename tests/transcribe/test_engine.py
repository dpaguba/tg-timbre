from pathlib import Path
from types import SimpleNamespace

import pytest

from timbre.transcribe.engine import TooLong, WhisperEngine, language_mode


class FakeModel:
    def __init__(self, texts=(), duration=3.0):
        self.texts = texts
        self.duration = duration
        self.calls = []
        self.decoded_segments = 0

    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        return self._segments(), SimpleNamespace(language="uk", duration=self.duration)

    def _segments(self):
        for index, text in enumerate(self.texts):
            self.decoded_segments += 1
            yield SimpleNamespace(start=float(index), end=float(index + 1), text=text)


class Loader:
    def __init__(self, texts=(), duration=3.0):
        self.texts = texts
        self.duration = duration
        self.loaded = []
        self.models = {}

    def __call__(self, name):
        self.loaded.append(name)
        self.models[name] = FakeModel(self.texts, self.duration)
        return self.models[name]


@pytest.mark.parametrize(
    ("languages", "expected"),
    [((), (None, False)), (("uk",), ("uk", False)), (("uk", "en", "ru"), (None, True))],
)
def test_language_mode_follows_timbre(languages, expected):
    assert language_mode(languages) == expected


def test_transcribe_passes_language_mode_and_vad():
    load = Loader()

    WhisperEngine(load).transcribe(Path("voice.ogg"), "small", ("uk", "en"), 1800)

    assert load.models["small"].calls == [
        ("voice.ogg", {"language": None, "multilingual": True, "vad_filter": True, "beam_size": 5})
    ]


def test_transcript_collects_segments():
    engine = WhisperEngine(Loader((" Привіт. ", " Hello")))

    transcript = engine.transcribe(Path("voice.ogg"), "small", (), 1800)

    assert transcript.text == "Привіт. Hello"
    assert transcript.language == "uk"
    assert transcript.duration == 3.0
    assert not transcript.empty


def test_blank_segments_mean_empty_transcript():
    engine = WhisperEngine(Loader((" ", "")))

    transcript = engine.transcribe(Path("voice.ogg"), "small", (), 1800)

    assert transcript.empty
    assert transcript.text == ""


def run(engine, *models):
    for model in models:
        engine.transcribe(Path("voice.ogg"), model, (), 1800)


def test_keeps_two_models_loaded():
    load = Loader()

    run(WhisperEngine(load), "small", "tiny", "small")

    assert load.loaded == ["small", "tiny"]


def test_third_model_evicts_least_recent():
    load = Loader()

    run(WhisperEngine(load), "small", "tiny", "base", "small")

    assert load.loaded == ["small", "tiny", "base", "small"]


def test_recently_used_model_survives_eviction():
    load = Loader()

    run(WhisperEngine(load), "small", "tiny", "small", "base", "small")

    assert load.loaded == ["small", "tiny", "base"]


def test_audio_longer_than_the_limit_stops_before_any_segment():
    load = Loader(("one", "two"), duration=1801.0)

    with pytest.raises(TooLong):
        WhisperEngine(load).transcribe(Path("voice.ogg"), "small", (), max_seconds=1800)

    assert load.models["small"].decoded_segments == 0


def test_audio_of_exactly_the_limit_is_transcribed():
    engine = WhisperEngine(Loader(("one",), duration=1800.0))

    assert engine.transcribe(Path("voice.ogg"), "small", (), max_seconds=1800).text == "one"
