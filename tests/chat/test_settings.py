from datetime import UTC, datetime

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Chat, InaccessibleMessage, Message, User

from tests.chat.test_routing import RoutingBot, make_message
from timbre.chat import router
from timbre.settings.keyboard import SettingsCallback, render
from timbre.settings.model import ChatSettings
from timbre.settings.store import SettingsStore
from timbre.transcribe.languages import MODELS


class RejectingBot(RoutingBot):
    def __init__(self, reason: str, answer_fails: bool = False) -> None:
        super().__init__()
        self.reason = reason
        self.answer_fails = answer_fails

    async def __call__(self, method, request_timeout=None):
        await super().__call__(method, request_timeout)
        if isinstance(method, EditMessageText):
            raise TelegramBadRequest(method=method, message=self.reason)
        if isinstance(method, AnswerCallbackQuery) and self.answer_fails:
            raise TelegramBadRequest(method=method, message="Bad Request: query is too old")


def menu_message(chat_id: int = 100, chat_type: str = "private") -> Message:
    return Message(
        message_id=9,
        date=datetime(2026, 12, 22, 13, 5, tzinfo=UTC),
        chat=Chat(id=chat_id, type=chat_type),
        text="menu",
    )


async def tap(tmp_path, bot: RoutingBot, action: str, value: str = "", **options) -> SettingsStore:
    store = SettingsStore(tmp_path / "timbre.db")
    message = options.get("message")
    query = CallbackQuery(
        id="tap",
        from_user=User(id=2, is_bot=False, first_name="Friend", language_code=options.get("lang", "en")),
        chat_instance="instance",
        data=SettingsCallback(action=action, value=value).pack(),
        message=message.as_(bot) if message else None,
    ).as_(bot)
    await router.propagate_event(
        "callback_query",
        query,
        bot=bot,
        settings_store=store,
        allowed_models=options.get("allowed_models", MODELS),
    )
    return store


def sent(bot: RoutingBot) -> list[type]:
    return [type(method) for method in bot.sent]


@pytest.mark.parametrize("chat_type", ["private", "group", "supergroup"])
@pytest.mark.parametrize("command", ["/settings", "/settings@GetTimbreBot"])
async def test_settings_command_opens_the_menu(tmp_path, chat_type, command):
    bot, store = RoutingBot(), SettingsStore(tmp_path / "timbre.db")
    await store.save(100, ChatSettings(model="tiny"))

    await router.propagate_event(
        "message",
        make_message(bot, chat_type, text=command),
        bot=bot,
        settings_store=store,
        allowed_models=MODELS,
    )

    body, markup = render("menu", ChatSettings(model="tiny"), "en", chat_type != "private", MODELS)
    [answer] = bot.sent
    assert isinstance(answer, SendMessage)
    assert (answer.text, answer.reply_markup) == (body, markup)


async def test_tapping_a_language_saves_and_redraws(tmp_path):
    bot = RoutingBot()

    store = await tap(tmp_path, bot, "language", "uk", message=menu_message(), lang="uk")

    saved = ChatSettings(languages=("uk",))
    assert await store.get(100) == saved
    assert sent(bot) == [EditMessageText, AnswerCallbackQuery]
    edit = bot.sent[0]
    assert (edit.chat_id, edit.message_id) == (100, 9)
    assert (edit.text, edit.reply_markup) == render("languages", saved, "uk", False, MODELS)


async def test_group_settings_are_stored_under_the_group(tmp_path):
    bot = RoutingBot()

    store = await tap(tmp_path, bot, "mode", message=menu_message(-500, "supergroup"))

    assert await store.get(-500) == ChatSettings(auto=True)
    assert await store.get(2) == ChatSettings()
    assert bot.sent[0].reply_markup == render("menu", ChatSettings(auto=True), "en", True, MODELS)[1]


async def test_a_model_that_is_not_allowed_is_not_saved(tmp_path):
    bot = RoutingBot()

    store = await tap(
        tmp_path, bot, "model", "large-v3", message=menu_message(), allowed_models=("tiny", "small")
    )

    assert await store.get(100) == ChatSettings()
    assert sent(bot) == [EditMessageText, AnswerCallbackQuery]


@pytest.mark.parametrize(
    "message",
    [None, InaccessibleMessage(chat=Chat(id=100, type="private"), message_id=9, date=0)],
    ids=["missing", "inaccessible"],
)
async def test_tap_on_an_unavailable_menu_is_only_answered(tmp_path, message):
    bot = RoutingBot()

    store = await tap(tmp_path, bot, "timestamps", message=message)

    assert await store.get(100) == ChatSettings()
    assert sent(bot) == [AnswerCallbackQuery]


async def test_unchanged_menu_is_still_answered(tmp_path):
    bot = RejectingBot("Bad Request: message is not modified")

    await tap(tmp_path, bot, "any_language", message=menu_message())

    assert sent(bot) == [EditMessageText, AnswerCallbackQuery]


async def test_other_edit_errors_are_not_hidden(tmp_path):
    bot = RejectingBot("Bad Request: chat not found")

    with pytest.raises(TelegramBadRequest):
        await tap(tmp_path, bot, "menu", message=menu_message())

    assert sent(bot) == [EditMessageText, AnswerCallbackQuery]


async def test_a_failed_answer_does_not_hide_the_edit_error(tmp_path):
    bot = RejectingBot("Bad Request: chat not found", answer_fails=True)

    with pytest.raises(TelegramBadRequest, match="chat not found"):
        await tap(tmp_path, bot, "menu", message=menu_message())


async def test_a_failed_answer_is_logged(tmp_path, caplog):
    bot = RejectingBot("Bad Request: message is not modified", answer_fails=True)

    await tap(tmp_path, bot, "menu", message=menu_message())

    assert "query is too old" in caplog.text
