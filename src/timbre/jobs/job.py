import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal

from timbre.settings.model import ChatSettings

MediaKind = Literal["voice", "video_note", "audio", "video", "document"]


@dataclass(frozen=True)
class Job:
    chat_id: int
    message_id: int
    file_id: str
    kind: MediaKind
    duration: int | None
    private: bool
    lang: str | None
    recorded_at: datetime
    settings: ChatSettings
    id: int | None = None
    attempts: int = 0

    def to_json(self) -> str:
        data = asdict(self)
        del data["id"]
        data["recorded_at"] = self.recorded_at.isoformat()
        data["settings"] = self.settings.to_json()
        return json.dumps(data)

    @classmethod
    def from_json(cls, raw: str, job_id: int) -> "Job":
        data = json.loads(raw)
        data["recorded_at"] = datetime.fromisoformat(data["recorded_at"])
        data["settings"] = ChatSettings.from_json(data["settings"])
        return cls(**data, id=job_id)
