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


@pytest.mark.parametrize("threads", ["two", "1.5", "-1"])
def test_cpu_threads_that_are_not_a_count_are_a_clear_error(threads):
    with pytest.raises(ConfigError) as error:
        Settings.from_env({"BOT_TOKEN": "t", "CPU_THREADS": threads})

    assert str(error.value) == f"CPU_THREADS must be a whole number of 0 or more, got '{threads}'."


@pytest.mark.parametrize("device", ["auto", "cpu", "cuda"])
def test_known_devices_are_accepted(device):
    assert Settings.from_env({"BOT_TOKEN": "t", "DEVICE": device}).device == device


def test_unknown_device_is_a_clear_error():
    with pytest.raises(ConfigError, match="DEVICE must be one of auto, cpu, cuda, got 'gpu'"):
        Settings.from_env({"BOT_TOKEN": "t", "DEVICE": "gpu"})


@pytest.mark.parametrize(
    "compute_type",
    [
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
    ],
)
def test_ctranslate2_compute_types_are_accepted(compute_type):
    assert Settings.from_env({"BOT_TOKEN": "t", "COMPUTE_TYPE": compute_type}).compute_type == compute_type


def test_unknown_compute_type_is_a_clear_error():
    with pytest.raises(ConfigError, match=r"COMPUTE_TYPE must be one of default, auto, int8, .*, got 'fp64'"):
        Settings.from_env({"BOT_TOKEN": "t", "COMPUTE_TYPE": "fp64"})
