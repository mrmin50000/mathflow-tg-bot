from __future__ import annotations

import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from mathflow.config import settings
from mathflow.db.models import AssignmentStatus, DailyAssignment, Tracker, TrackerStatus
from mathflow.db.session import SessionFactory
from mathflow.services.planner import calculate_daily_quota, estimate_minutes, is_study_day, remaining_study_days
from mathflow.texts.utils import count_ru, days_left_text, format_weekday_date_ru, h
from mathflow.bot.keyboards import panic_keyboard, review_keyboard, today_card_keyboard
from mathflow.services.tracker_service import (
    get_due_reviews,
    get_error_topics,
    get_or_create_today_assignment,
    today_moscow,
)

logger = logging.getLogger(__name__)


async def _get_active_tracker_ids() -> list[int]:
    async with SessionFactory() as session:
        res = await session.execute(select(Tracker.id).where(Tracker.status == TrackerStatus.ACTIVE))
        return list(res.scalars().all())


async def send_morning_cards(bot: Bot) -> None:
    today = today_moscow()
    tracker_ids = await _get_active_tracker_ids()
    for tracker_id in tracker_ids:
        try:
            panic_text = None
            card_text = None
            user_id = None
            async with SessionFactory() as session:
                async with session.begin():
                    stmt = (
                        select(Tracker)
                        .options(selectinload(Tracker.textbook), selectinload(Tracker.user))
                        .where(Tracker.id == tracker_id, Tracker.status == TrackerStatus.ACTIVE)
                    )
                    res = await session.execute(stmt)
                    tracker = res.scalar_one_or_none()
                    if not tracker:
                        continue
                    if not is_study_day(today, tracker.study_days):
                        continue

                    user = tracker.user
                    if user.last_active_date and (today - user.last_active_date).days >= 3:
                        remaining = max(0, tracker.problem_end - tracker.next_problem_cursor + 1)
                        days_left = remaining_study_days(today, tracker.deadline_date, tracker.study_days, include_today=is_study_day(today, tracker.study_days))
                        new_quota = calculate_daily_quota(remaining, days_left)
                        old_quota = tracker.daily_quota
                        tracker.daily_quota = new_quota
                        panic_text = (
                            "🚨 <b>Режим паники</b>\n\n"
                            f"3+ дня без занятий по «{h(tracker.textbook.title)}».\n"
                            f"Осталось задач: {remaining}. {days_left_text((tracker.deadline_date - today).days)}.\n"
                            f"Норма пересчитана: {old_quota} → {new_quota} задач/учебный день.\n\n"
                            "Выбери, как догоняем: сдвинуть график или добавить учебные дни."
                        )

                    assignment = await get_or_create_today_assignment(session, tracker, today=today)
                    if not assignment:
                        continue
                    days_left_deadline = (tracker.deadline_date - today).days
                    est = estimate_minutes(assignment.planned_count)
                    deadline_line = days_left_text(days_left_deadline)
                    if days_left_deadline < 0:
                        deadline_line = f"⚠️ {deadline_line}"
                    card_text = (
                        f"📅 Доброе утро! Сегодня {format_weekday_date_ru(today)}.\n"
                        f"{deadline_line}!\n\n"
                        f"📚 <b>{h(tracker.textbook.title)}</b>\n"
                        f"Твоя миссия на сегодня: №{assignment.problem_from}–{assignment.problem_to} "
                        f"({count_ru(assignment.planned_count, 'задача', 'задачи', 'задач')}).\n"
                        f"Прогноз времени: ~{count_ru(est, 'минута', 'минуты', 'минут')}.\n\n"
                        f"Открой бота и нажми «📅 Сегодня», чтобы начать."
                    )
                    user_id = tracker.user_id

            if not user_id or not card_text:
                continue
            if panic_text:
                try:
                    await bot.send_message(user_id, panic_text, parse_mode="HTML", reply_markup=panic_keyboard())
                except Exception:
                    logger.exception("Failed to send panic to user %s", user_id)
            try:
                await bot.send_message(user_id, card_text, parse_mode="HTML", reply_markup=today_card_keyboard())
            except Exception:
                logger.exception("Failed to send morning card to user %s", user_id)
        except Exception:
            logger.exception("Morning job failed for tracker %s", tracker_id)


async def send_evening_reminders(bot: Bot) -> None:
    today = today_moscow()
    async with SessionFactory() as session:
        async with session.begin():
            stmt = (
                select(DailyAssignment)
                .join(Tracker, Tracker.id == DailyAssignment.tracker_id)
                .options(selectinload(DailyAssignment.tracker).selectinload(Tracker.textbook))
                .where(
                    DailyAssignment.date == today,
                    DailyAssignment.status != AssignmentStatus.DONE,
                    Tracker.status == TrackerStatus.ACTIVE,
                )
            )
            res = await session.execute(stmt)
            assignments = list(res.scalars().all())
            reminders = []
            for a in assignments:
                left = max(0, a.planned_count - a.completed_count)
                reminders.append((a.tracker.user_id, a.tracker.textbook.title, left, a.problem_from, a.problem_to))

    for user_id, title, left, p_from, p_to in reminders:
        try:
            await bot.send_message(
                user_id,
                f"⏰ Напоминание: квота на сегодня ещё не закрыта.\n"
                f"📚 {h(title)}: осталось {count_ru(left, 'задача', 'задачи', 'задач')} (№{p_from}–{p_to}).\n"
                f"Зайди в «📅 Сегодня» и отметь прогресс.",
            )
        except Exception:
            logger.exception("Failed to send evening reminder to user %s", user_id)


async def send_weekly_review(bot: Bot) -> None:
    today = today_moscow()
    tracker_ids = await _get_active_tracker_ids()
    for tracker_id in tracker_ids:
        try:
            async with SessionFactory() as session:
                async with session.begin():
                    stmt = (
                        select(Tracker)
                        .options(selectinload(Tracker.textbook))
                        .where(Tracker.id == tracker_id, Tracker.status == TrackerStatus.ACTIVE)
                    )
                    res = await session.execute(stmt)
                    tracker = res.scalar_one_or_none()
                    if not tracker:
                        continue
                    reviews = await get_due_reviews(session, tracker.id, today=today, limit=10)
                    topics = await get_error_topics(session, tracker.id, limit=5)
                    user_id = tracker.user_id
                    title = h(tracker.textbook.title)
                    review_items = [(log.id, log.problem_number, log.error_topic) for log in reviews[:7]]
            if not review_items and not topics:
                continue
            lines = [
                "📆 <b>Еженедельная сводка по ошибкам</b>",
                f"📚 {title}",
                "",
            ]
            if review_items:
                lines.append("Задачи для повторения — отметь результат кнопкой ниже:")
                for _log_id, num, topic in review_items:
                    suffix = f" — {h(topic)}" if topic else ""
                    lines.append(f"• №{num}{suffix}")
            if topics:
                lines.append("")
                lines.append("Топ проблемных тем:")
                for name, cnt in topics:
                    lines.append(f"• {h(name)} — {cnt}")
            lines.append("")
            lines.append("Закрой долги на этой неделе — так математика реально закрепляется.")
            markup = review_keyboard([(log_id, num) for log_id, num, _ in review_items]) if review_items else None
            await bot.send_message(user_id, "\n".join(lines), parse_mode="HTML", reply_markup=markup)
        except Exception:
            logger.exception("Weekly review failed for tracker %s", tracker_id)


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.tz)
    scheduler.add_job(send_morning_cards, "cron", hour=settings.morning_hour, minute=settings.morning_minute, args=[bot], id="morning_cards", replace_existing=True)
    scheduler.add_job(send_evening_reminders, "cron", hour=settings.evening_hour, minute=settings.evening_minute, args=[bot], id="evening_reminders", replace_existing=True)
    scheduler.add_job(
        send_weekly_review,
        "cron",
        day_of_week=settings.weekly_review_weekday,
        hour=settings.weekly_review_hour,
        minute=settings.weekly_review_minute,
        args=[bot],
        id="weekly_review",
        replace_existing=True,
    )
    return scheduler
