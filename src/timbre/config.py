import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from timbre.transcribe.languages import MODELS


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    token: str
    data_dir: Path
    model_dir: str | None
    device: str
    compute_type: str
    cpu_threads: int
    allowed_models: tuple[str, ...]

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        token = env.get("BOT_TOKEN")
        if not token:
            raise ConfigError(
                "BOT_TOKEN is not set. Copy .env.example to .env and put the BotFather token there."
            )
        return cls(
            token=token,
            data_dir=Path(env.get("DATA_DIR") or "data"),
            model_dir=env.get("MODEL_DIR") or None,
            device=env.get("DEVICE") or "auto",
            compute_type=env.get("COMPUTE_TYPE") or "int8",
            cpu_threads=int(env.get("CPU_THREADS") or 0),
            allowed_models=_allowed_models(env.get("ALLOWED_MODELS", "")),
        )


def _allowed_models(raw: str) -> tuple[str, ...]:
    names = tuple(name.strip() for name in raw.split(",") if name.strip())
    unknown = [name for name in names if name not in MODELS]
    if unknown:
        raise ConfigError(
            f"ALLOWED_MODELS has unknown models: {', '.join(unknown)}. Choose from: {', '.join(MODELS)}."
        )
    return names or MODELS
