from pathlib import Path

import pytest

from timbre import storage


@pytest.fixture
def database(tmp_path) -> Path:
    path = tmp_path / "timbre.db"
    storage.init(path)
    return path
