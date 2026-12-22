from pathlib import Path

import pytest

from timbre.config import ConfigError, Settings
from timbre.transcribe.languages import MODELS


def test_reads_everything_from_the_environment():
    settings = Settings.from_env(
        {
            "BOT_TOKEN": "t",
            "DATA_DIR": "/srv/timbre",
            "MODEL_DIR": "/m",
            "DEVICE": "cpu",
            "COMPUTE_TYPE": "int8",
            "CPU_THREADS": "2",
            "ALLOWED_MODELS": "tiny, small",
        }
    )
    assert settings == Settings("t", Path("/srv/timbre"), "/m", "cpu", "int8", 2, ("tiny", "small"))


def test_defaults():
    settings = Settings.from_env({"BOT_TOKEN": "t"})
    assert (settings.data_dir, settings.model_dir, settings.device) == (Path("data"), None, "auto")
    assert (settings.compute_type, settings.cpu_threads, settings.allowed_models) == ("int8", 0, MODELS)


def test_empty_values_mean_the_defaults():
    names = ("DATA_DIR", "MODEL_DIR", "DEVICE", "COMPUTE_TYPE", "CPU_THREADS", "ALLOWED_MODELS")
    settings = Settings.from_env({"BOT_TOKEN": "t", **dict.fromkeys(names, "")})
    assert settings == Settings.from_env({"BOT_TOKEN": "t"})


def test_missing_token_is_a_clear_error():
    with pytest.raises(ConfigError, match="BOT_TOKEN"):
        Settings.from_env({})


def test_unknown_model_is_a_clear_error():
    with pytest.raises(ConfigError, match="huge"):
        Settings.from_env({"BOT_TOKEN": "t", "ALLOWED_MODELS": "small,huge"})
