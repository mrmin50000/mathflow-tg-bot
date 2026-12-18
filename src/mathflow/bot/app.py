from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from mathflow.bot.handlers import router
from mathflow.config import settings

COMMANDS = [
    BotCommand(command="new", description="Создать дедлайн"),
    BotCommand(command="deadlines", description="Активные дедлайны"),
    BotCommand(command="saying", description="Придумать поговорку"),
    BotCommand(command="cancel", description="Отменить ввод"),
]


async def on_startup(bot: Bot) -> None:
    await bot.set_my_commands(COMMANDS)


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    return dp


def create_bot() -> Bot:
    return Bot(token=settings.bot_token)


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
