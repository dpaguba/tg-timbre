from collections import OrderedDict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

from timbre.transcribe.transcript import Segment, Transcript


def language_mode(languages: Sequence[str]) -> tuple[str | None, bool]:
    if len(languages) == 1:
        return languages[0], False
    return None, len(languages) > 1


class TooLong(Exception):
    pass


class Engine(Protocol):
    def transcribe(
        self, path: Path, model: str, languages: Sequence[str], max_seconds: float
    ) -> Transcript: ...


class WhisperEngine:
    def __init__(self, load: Callable[[str], Any], keep: int = 2) -> None:
        self._load = load
        self._keep = keep
        self._models: OrderedDict[str, Any] = OrderedDict()

    def transcribe(self, path: Path, model: str, languages: Sequence[str], max_seconds: float) -> Transcript:
        language, multilingual = language_mode(languages)
        segments, info = self._model(model).transcribe(
            str(path),
            language=language,
            multilingual=multilingual,
            vad_filter=True,
            beam_size=5,
        )
        if info.duration > max_seconds:
            raise TooLong
        return Transcript(
            segments=tuple(
                Segment(start=float(segment.start), end=float(segment.end), text=segment.text)
                for segment in segments
            ),
            language=info.language,
            duration=float(info.duration),
        )

    def _model(self, name: str) -> Any:
        if name in self._models:
            self._models.move_to_end(name)
        else:
            while len(self._models) >= self._keep:
                self._models.popitem(last=False)
            self._models[name] = self._load(name)
        return self._models[name]


def whisper_loader(
    model_dir: str | None, device: str, compute_type: str, cpu_threads: int
) -> Callable[[str], Any]:
    def load(name: str) -> Any:
        from faster_whisper import WhisperModel

        return WhisperModel(
            name,
            device=device,
            compute_type=compute_type,
            download_root=model_dir,
            cpu_threads=cpu_threads,
        )

    return load
