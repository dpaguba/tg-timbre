from aiogram import Router

from timbre.chat import group, private

router = Router(name="chat")
router.include_routers(private.router, group.router)
