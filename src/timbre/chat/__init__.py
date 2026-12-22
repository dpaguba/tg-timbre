from aiogram import Router

from timbre.chat import group, private, settings

router = Router(name="chat")
router.include_routers(settings.router, private.router, group.router)
