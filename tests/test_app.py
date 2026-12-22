import asyncio
import logging
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import GetMe

from timbre import app
from timbre.config import Settings


class Startup:
    def __init__(self, workdir) -> None:
        self.workdir = workdir
        self.events: list[str] = []
        self.leftovers: list[str] = []
        self.data: dict = {}
        self.resumed = 0
        self.polling_error: Exception | None = None


@pytest.fixture
def startup(tmp_path, monkeypatch):
    state = Startup(tmp_path / "work")

    class Bot:
        def __init__(self, token) -> None:
            self.session = SimpleNamespace(close=self.close)

        async def close(self):
            state.events.append("close")

        async def get_me(self):
            state.leftovers = [entry.name for entry in state.workdir.glob("*")]
            state.events.append("get_me")
            return SimpleNamespace(username="GetTimbreBot")

    class Worker:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def resume(self):
            state.events.append("resume")
            return state.resumed

        async def run(self):
            state.events.append("run")
            try:
                await asyncio.Event().wait()
            finally:
                state.events.append("stopped")

    class Dispatcher:
        def __init__(self, **data) -> None:
            state.data = data

        def include_router(self, router):
            pass

        async def start_polling(self, bot):
            await asyncio.sleep(0)
            state.events.append("poll")
            if state.polling_error:
                raise state.polling_error

    async def sync_profile(bot):
        state.events.append("sync_profile")

    monkeypatch.setattr(app, "Bot", Bot)
    monkeypatch.setattr(app, "Worker", Worker)
    monkeypatch.setattr(app, "Dispatcher", Dispatcher)
    monkeypatch.setattr(app, "sync_profile", sync_profile)
    return state


def make_settings(data_dir) -> Settings:
    return Settings.from_env({"BOT_TOKEN": "token", "DATA_DIR": str(data_dir), "ALLOWED_MODELS": "tiny"})


async def test_resumes_once_then_works_next_to_polling_and_stops_the_worker(tmp_path, startup):
    await app.run(make_settings(tmp_path))

    assert startup.events == ["get_me", "sync_profile", "resume", "run", "poll", "stopped", "close"]
    assert set(startup.data) == {"worker", "settings_store", "allowed_models"}
    assert startup.data["allowed_models"] == ("tiny",)


async def test_creates_the_database_on_start(tmp_path, startup):
    await app.run(make_settings(tmp_path / "data"))

    with closing(sqlite3.connect(tmp_path / "data" / "timbre.db")) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"jobs", "settings"} <= tables


async def test_logs_how_many_jobs_were_resumed(tmp_path, startup, caplog):
    startup.resumed = 3

    with caplog.at_level(logging.INFO, logger="timbre"):
        await app.run(make_settings(tmp_path))

    assert "resumed 3 jobs" in [record.getMessage() for record in caplog.records]


async def test_stops_the_worker_when_polling_fails(tmp_path, startup):
    startup.polling_error = RuntimeError("polling broke")

    with pytest.raises(RuntimeError):
        await app.run(make_settings(tmp_path))

    assert startup.events[-2:] == ["stopped", "close"]


async def test_deletes_left_over_audio_before_connecting(tmp_path, startup):
    crashed = startup.workdir / "tmpcrashed"
    crashed.mkdir(parents=True)
    (crashed / "media").write_bytes(b"voice")
    (startup.workdir / "stray").write_bytes(b"voice")
    (tmp_path / "timbre.db").write_bytes(b"")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "kept").write_bytes(b"kept")
    (startup.workdir / "link").symlink_to(outside)

    await app.run(make_settings(tmp_path))

    assert startup.leftovers == []
    assert (tmp_path / "timbre.db").exists()
    assert (outside / "kept").exists()


async def test_waits_out_flood_control_before_starting(monkeypatch):
    calls = []

    class FloodedBot:
        async def get_me(self):
            calls.append("get_me")
            if len(calls) == 1:
                raise TelegramRetryAfter(GetMe(), "Flood control exceeded", retry_after=3)
            return SimpleNamespace(username="GetTimbreBot")

    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(app.asyncio, "sleep", fake_sleep)

    me = await app.wait_for_telegram(FloodedBot())

    assert me.username == "GetTimbreBot"
    assert calls == ["get_me", "get_me"]
    assert sleeps == [3]


def test_main_stops_with_a_clear_message_without_a_token(monkeypatch):
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    monkeypatch.setattr(app, "load_dotenv", lambda: None)

    with pytest.raises(SystemExit) as stop:
        app.main()

    assert "BOT_TOKEN" in str(stop.value)
