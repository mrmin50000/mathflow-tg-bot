from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from mathflow.bot.keyboards import saying_keyboard
from mathflow.config import settings
from mathflow.formatting import APP_TZ, now_local
from mathflow.messages import daily_reminder_text, deadline_expired_text
from mathflow.saying_storage import saying_storage
from mathflow.sayings import format_saying, generate_saying
from mathflow.storage import storage

logger = logging.getLogger(__name__)


async def send_daily_reminders(bot: Bot) -> None:
    now = now_local()
    deadlines = await storage.all()
    active = sorted(
        [d for d in deadlines if not d.expired_notified and d.expires_at > now],
        key=lambda d: d.expires_at,
    )
    if not active:
        return
    if not settings.group_chat_id:
        logger.warning("GROUP_CHAT_ID не задан — ежедневное напоминание не отправлено")
        return
    try:
        await bot.send_message(settings.group_chat_id, daily_reminder_text(active, now))
    except Exception:
        logger.exception("Failed to send daily reminder")


async def send_expired_notifications(bot: Bot) -> None:
    now = now_local()
    deadlines = await storage.all()
    due = sorted(
        [d for d in deadlines if not d.expired_notified and d.expires_at <= now],
        key=lambda d: d.expires_at,
    )
    if not due:
        return
    if not settings.group_chat_id:
        logger.warning("GROUP_CHAT_ID не задан — уведомления об окончании дедлайнов не отправлены")
        return
    for deadline in due:
        try:
            await bot.send_message(settings.group_chat_id, deadline_expired_text(deadline))
        except Exception:
            logger.exception("Failed to send expiration message for deadline %s", deadline.id)
            continue
        await storage.mark_expired(deadline.id)


async def send_saying(bot: Bot) -> None:
    if not settings.group_chat_id:
        logger.warning("GROUP_CHAT_ID не задан — поговорка дня не отправлена")
        return
    saying_text = await generate_saying()
    record = await saying_storage.add(saying_text)
    try:
        await bot.send_message(
            settings.group_chat_id,
            format_saying(record.text),
            reply_markup=saying_keyboard(record.id),
        )
    except Exception:
        logger.exception("Failed to send saying to group chat")


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.tz)
    scheduler.add_job(
        send_daily_reminders,
        "cron",
        hour=settings.reminder_hour,
        minute=settings.reminder_minute,
        args=[bot],
        id="daily_reminders",
        replace_existing=True,
    )
    scheduler.add_job(
        send_expired_notifications,
        "interval",
        seconds=30,
        args=[bot],
        id="expired_notifications",
        replace_existing=True,
        next_run_time=datetime.now(APP_TZ),
    )
    scheduler.add_job(
        send_saying,
        "cron",
        hour=10,
        minute=0,
        args=[bot],
        id="saying_morning",
        replace_existing=True,
    )
    scheduler.add_job(
        send_saying,
        "cron",
        hour=22,
        minute=20,
        args=[bot],
        id="saying_evening",
        replace_existing=True,
    )
    return scheduler
