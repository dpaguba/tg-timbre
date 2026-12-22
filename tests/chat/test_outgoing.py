import logging

from aiogram.exceptions import ClientDecodeError

from tests.fakes import FakeBot, every_reaction
from timbre.chat.outgoing import react


async def test_a_reaction_answered_with_a_gateway_page_is_only_logged(caplog):
    error = ClientDecodeError("Failed to decode object", ValueError("not json"), "<html>502</html>")
    bot = FakeBot(reaction_errors=every_reaction(error))

    with caplog.at_level(logging.WARNING, logger="timbre"):
        await react(bot, 100, 7, "\U0001f44d")

    assert "reaction refused in chat 100" in caplog.text
