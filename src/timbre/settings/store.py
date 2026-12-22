from pathlib import Path

from timbre import storage
from timbre.settings.model import ChatSettings


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    async def get(self, chat_id: int) -> ChatSettings:
        rows = await storage.run(self._path, "SELECT data FROM settings WHERE chat_id = ?", (chat_id,))
        return ChatSettings.from_json(rows[0]["data"]) if rows else ChatSettings()

    async def save(self, chat_id: int, settings: ChatSettings) -> None:
        await storage.run(
            self._path,
            "INSERT INTO settings (chat_id, data) VALUES (?, ?) "
            "ON CONFLICT (chat_id) DO UPDATE SET data = excluded.data",
            (chat_id, settings.to_json()),
        )
