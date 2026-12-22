from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore


async def test_unknown_chat_gets_defaults(tmp_path):
    store = SettingsStore(tmp_path / "data" / "timbre.db")

    assert await store.get(1) == ChatSettings()


async def test_saved_settings_come_back_after_reopening(tmp_path):
    path = tmp_path / "timbre.db"
    await SettingsStore(path).save(-100, ChatSettings(model="tiny"))
    await SettingsStore(path).save(-100, ChatSettings(languages=("uk",), auto=True))

    assert await SettingsStore(path).get(-100) == ChatSettings(languages=("uk",), auto=True)
    assert await SettingsStore(path).get(5) == ChatSettings()
