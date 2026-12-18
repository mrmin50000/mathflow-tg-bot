from __future__ import annotations

import asyncio
import logging

from mathflow.bot.app import create_bot, create_dispatcher, on_startup, setup_logging
from mathflow.scheduler.jobs import setup_scheduler


async def run() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)

    from mathflow.config import settings

    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN не задан. Укажи его в .env или переменных окружения.")
    if not settings.group_chat_id:
        logger.warning("GROUP_CHAT_ID не задан — сообщения в групповой чат отправляться не будут.")
    if not settings.admin_id_set:
        logger.warning("ADMIN_IDS не задан — команды в личке будут недоступны.")
    if not settings.opencode_api_key:
        logger.warning("OPENCODE_API_KEY не задан — будет использоваться запасное наказание.")

    bot = create_bot()
    dp = create_dispatcher()

    await on_startup(bot)

    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("Scheduler started")

    try:
        logger.info("Bot starting polling")
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
