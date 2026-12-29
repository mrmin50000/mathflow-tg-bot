from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from mathflow.bot.keyboards import quiz_keyboard
from mathflow.config import settings
from mathflow.formatting import APP_TZ, now_local
from mathflow.messages import daily_reminder_text, deadline_expired_text
from mathflow.quiz import format_quiz_text, generate_quiz, quiz_storage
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


async def send_daily_quiz(bot: Bot) -> None:
    if not settings.group_chat_id:
        logger.warning("GROUP_CHAT_ID не задан — квиз дня не отправлен")
        return
    now = now_local()
    deadlines = await storage.all()
    active = sorted(
        [d for d in deadlines if not d.expired_notified and d.expires_at > now and d.topic.strip()],
        key=lambda d: d.expires_at,
    )
    if not active:
        logger.info("Нет активных дедлайнов с темой — квиз дня пропущен")
        return
    topic = active[0].topic.strip()
    recent = await quiz_storage.recent_questions()
    data = await generate_quiz(topic, recent)
    if not data:
        logger.warning("Не удалось сгенерировать квиз по теме %s", topic)
        return
    quiz = await quiz_storage.create(topic=topic, **data)
    try:
        await bot.send_message(
            settings.group_chat_id,
            format_quiz_text(quiz),
            reply_markup=quiz_keyboard(quiz),
        )
    except Exception:
        logger.exception("Failed to send daily quiz")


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
        send_daily_quiz,
        "cron",
        hour=settings.quiz_hour,
        minute=settings.quiz_minute,
        args=[bot],
        id="daily_quiz",
        replace_existing=True,
    )
    return scheduler
