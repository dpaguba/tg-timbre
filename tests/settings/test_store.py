from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore


async def test_unknown_chat_gets_defaults(database):
    store = SettingsStore(database)

    assert await store.get(1) == ChatSettings()


async def test_saved_settings_come_back_after_reopening(database):
    await SettingsStore(database).save(-100, ChatSettings(model="tiny"))
    await SettingsStore(database).save(-100, ChatSettings(languages=("uk",), auto=True))

    assert await SettingsStore(database).get(-100) == ChatSettings(languages=("uk",), auto=True)
    assert await SettingsStore(database).get(5) == ChatSettings()
