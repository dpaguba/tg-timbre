import sqlite3

import pytest

from timbre import storage


async def test_init_creates_the_folder_and_both_tables(tmp_path):
    path = tmp_path / "data" / "timbre.db"

    storage.init(path)
    storage.init(path)

    rows = await storage.run(path, "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
    assert [row["name"] for row in rows] == ["jobs", "settings", "sqlite_sequence"]


async def test_run_only_executes_the_statement(tmp_path):
    path = tmp_path / "timbre.db"

    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        await storage.run(path, "SELECT data FROM jobs")
