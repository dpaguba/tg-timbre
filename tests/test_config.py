from pathlib import Path

import pytest

from timbre.config import Config, ConfigError
from timbre.transcribe.languages import MODELS


def test_reads_everything_from_the_environment():
    config = Config.from_env(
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
    assert config == Config("t", Path("/srv/timbre"), "/m", "cpu", "int8", 2, ("tiny", "small"))


def test_defaults():
    config = Config.from_env({"BOT_TOKEN": "t"})
    assert (config.data_dir, config.model_dir, config.device) == (Path("data"), None, "auto")
    assert (config.compute_type, config.cpu_threads, config.allowed_models) == ("int8", 0, MODELS)


def test_empty_values_mean_the_defaults():
    names = ("DATA_DIR", "MODEL_DIR", "DEVICE", "COMPUTE_TYPE", "CPU_THREADS", "ALLOWED_MODELS")
    config = Config.from_env({"BOT_TOKEN": "t", **dict.fromkeys(names, "")})
    assert config == Config.from_env({"BOT_TOKEN": "t"})


def test_missing_token_is_a_clear_error():
    with pytest.raises(ConfigError, match="BOT_TOKEN"):
        Config.from_env({})


def test_unknown_model_is_a_clear_error():
    with pytest.raises(ConfigError, match="huge"):
        Config.from_env({"BOT_TOKEN": "t", "ALLOWED_MODELS": "small,huge"})


@pytest.mark.parametrize("threads", ["two", "1.5", "-1"])
def test_cpu_threads_that_are_not_a_count_are_a_clear_error(threads):
    with pytest.raises(ConfigError) as error:
        Config.from_env({"BOT_TOKEN": "t", "CPU_THREADS": threads})

    assert str(error.value) == f"CPU_THREADS must be a whole number of 0 or more, got '{threads}'."


@pytest.mark.parametrize("device", ["auto", "cpu", "cuda"])
def test_known_devices_are_accepted(device):
    assert Config.from_env({"BOT_TOKEN": "t", "DEVICE": device}).device == device


def test_unknown_device_is_a_clear_error():
    with pytest.raises(ConfigError, match="DEVICE must be one of auto, cpu, cuda, got 'gpu'"):
        Config.from_env({"BOT_TOKEN": "t", "DEVICE": "gpu"})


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
    assert Config.from_env({"BOT_TOKEN": "t", "COMPUTE_TYPE": compute_type}).compute_type == compute_type


def test_unknown_compute_type_is_a_clear_error():
    with pytest.raises(ConfigError, match=r"COMPUTE_TYPE must be one of default, auto, int8, .*, got 'fp64'"):
        Config.from_env({"BOT_TOKEN": "t", "COMPUTE_TYPE": "fp64"})
