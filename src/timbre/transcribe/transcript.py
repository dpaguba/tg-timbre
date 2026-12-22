from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Transcript:
    segments: tuple[Segment, ...]
    language: str | None
    duration: float

    @property
    def text(self) -> str:
        return " ".join(stripped for segment in self.segments if (stripped := segment.text.strip()))

    @property
    def empty(self) -> bool:
        return not self.text
