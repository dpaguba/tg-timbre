import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS settings (chat_id INTEGER PRIMARY KEY, data TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)",
)


async def run(path: Path, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return await asyncio.to_thread(_execute, path, sql, params)


def _execute(path: Path, sql: str, params: tuple) -> list[sqlite3.Row]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.row_factory = sqlite3.Row
        for statement in SCHEMA:
            connection.execute(statement)
        return connection.execute(sql, params).fetchall()
