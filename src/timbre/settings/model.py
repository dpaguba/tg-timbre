import json
from dataclasses import asdict, dataclass, replace
from typing import Any

from timbre.export.formats import FILE_FORMATS, FileFormat
from timbre.transcribe.languages import DEFAULT_MODEL, LANGUAGES, MODELS

LANGUAGE_CODES = tuple(code for code, _ in LANGUAGES)


@dataclass(frozen=True)
class ChatSettings:
    languages: tuple[str, ...] = ()
    model: str = DEFAULT_MODEL
    file_format: FileFormat = "md"
    timestamps: bool = False
    auto: bool = False

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> "ChatSettings":
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        fields: dict[str, Any] = {}
        languages = data.get("languages")
        if isinstance(languages, list) and all(code in LANGUAGE_CODES for code in languages):
            fields["languages"] = tuple(languages)
        if data.get("model") in MODELS:
            fields["model"] = data["model"]
        if data.get("file_format") in FILE_FORMATS:
            fields["file_format"] = data["file_format"]
        for name in ("timestamps", "auto"):
            if isinstance(data.get(name), bool):
                fields[name] = data[name]
        return cls(**fields)


def toggle_language(settings: ChatSettings, code: str) -> ChatSettings:
    selected = set(settings.languages) ^ {code}
    return replace(settings, languages=tuple(known for known in LANGUAGE_CODES if known in selected))
