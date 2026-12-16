from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from mathflow.bot.handlers import routers
from mathflow.config import settings
from mathflow.db.base import Base
from mathflow.db.session import engine
from mathflow.scheduler.jobs import setup_scheduler


async def on_startup(bot: Bot) -> None:
    # MVP convenience: create tables if migrations were not run yet.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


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
