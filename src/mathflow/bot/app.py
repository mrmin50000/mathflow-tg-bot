from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from mathflow.bot.handlers import routers
from mathflow.config import settings
from mathflow.scheduler.jobs import setup_scheduler

COMMANDS = [
    BotCommand(command="start", description="Запуск и меню"),
    BotCommand(command="today", description="План на сегодня"),
    BotCommand(command="new", description="Создать трекер"),
    BotCommand(command="stats", description="Статистика"),
    BotCommand(command="review", description="Повторение ошибок"),
    BotCommand(command="help", description="Помощь"),
]


async def on_startup(bot: Bot) -> None:
    await bot.set_my_commands(COMMANDS)


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    for r in routers:
        dp.include_router(r)
    return dp


def create_bot() -> Bot:
    return Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
