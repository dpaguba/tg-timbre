import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from timbre.transcribe.languages import MODELS

DEVICES = ("auto", "cpu", "cuda")
COMPUTE_TYPES = (
    "default",
    "auto",
    "int8",
    "int8_float32",
    "int8_float16",
    "int8_bfloat16",
    "int16",
    "float16",
    "bfloat16",
    "float32",
)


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
            device=_one_of("DEVICE", env.get("DEVICE") or "auto", DEVICES),
            compute_type=_one_of("COMPUTE_TYPE", env.get("COMPUTE_TYPE") or "int8", COMPUTE_TYPES),
            cpu_threads=_thread_count(env.get("CPU_THREADS") or "0"),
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


def _one_of(name: str, value: str, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ConfigError(f"{name} must be one of {', '.join(allowed)}, got '{value}'.")
    return value


def _thread_count(raw: str) -> int:
    count = raw.strip()
    if not (count.isascii() and count.isdigit()):
        raise ConfigError(f"CPU_THREADS must be a whole number of 0 or more, got '{raw}'.")
    return int(count)
