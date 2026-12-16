from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from mathflow.bot.keyboards import main_menu
from mathflow.db.session import SessionFactory
from mathflow.texts.utils import h
from mathflow.services.tracker_service import (
    get_active_tracker,
    get_due_reviews,
    get_error_topics,
    get_or_create_user,
    get_stats,
    today_moscow,
)

router = Router()


@router.message(Command("stats"))
@router.message(F.text == "📊 Моя статистика")
async def show_stats(message: Message) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, message.from_user.id, message.from_user.username)
            stats = await get_stats(session, message.from_user.id)
            if not stats:
                await message.answer("Пока нет активного трекера. Создай его через «📚 Создать трекер».", reply_markup=main_menu())
                return
            tracker = await get_active_tracker(session, message.from_user.id)
            topics = await get_error_topics(session, tracker.id, limit=7) if tracker else []
            reviews = await get_due_reviews(session, tracker.id, limit=5) if tracker else []

    progress_pct = int((stats.done / stats.total) * 100) if stats.total else 0
    lines = [
        "📊 <b>Статистика</b>",
        "",
        f"📚 Учебник: <b>{h(stats.title)}</b>",
        f"✅ Решено: {stats.done}/{stats.total} ({progress_pct}%)",
        f"📖 С разбором: {stats.helped}",
        f"❌ Ошибок: {stats.errors}",
        f"⏭ Пропущено: {stats.skipped}",
        f"📌 Осталось: {stats.remaining}",
        f"🎯 Норма сейчас: ~{stats.daily_quota} задач/учебный день",
        f"📅 Дедлайн: {stats.deadline.strftime('%d.%m.%Y')}",
        f"🔥 Серия: {stats.streak} дн. (лучшее: {stats.best_streak})",
    ]

    if topics:
        lines.append("")
        lines.append("🧠 <b>Карта пробелов (топ тем):</b>")
        for name, cnt in topics:
            lines.append(f"• {h(name)} — {cnt}")

    if reviews:
        lines.append("")
        lines.append("🔁 <b>К повторению сейчас:</b>")
        for log in reviews:
            topic = f" ({h(log.error_topic)})" if log.error_topic else ""
            lines.append(f"• №{log.problem_number}{topic}")

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=main_menu())


@router.message(Command("review"))
@router.message(F.text == "🔁 Повторение ошибок")
async def show_review(message: Message) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, message.from_user.id, message.from_user.username)
            tracker = await get_active_tracker(session, message.from_user.id)
            if not tracker:
                await message.answer("Нет активного трекера.", reply_markup=main_menu())
                return
            reviews = await get_due_reviews(session, tracker.id, today=today_moscow(), limit=15)
            topics = await get_error_topics(session, tracker.id, limit=10)

    if not reviews and not topics:
        await message.answer("Пока нет задач в красной зоне. Ошибки и разборы будут попадать сюда.", reply_markup=main_menu())
        return

    lines = ["🔁 <b>Работа над ошибками</b>", ""]
    if reviews:
        lines.append("Сегодня стоит повторить:")
        for log in reviews:
            topic = f" — {h(log.error_topic)}" if log.error_topic else ""
            status = "ошибка" if log.status.value == "error" else "разбор"
            lines.append(f"• №{log.problem_number} ({status}){topic}")
        lines.append("")
        lines.append("Открой эти номера, реши снова и отметь результат в отчёте «📅 Сегодня».")
    else:
        lines.append("На сегодня просроченных повторений нет.")

    if topics:
        lines.append("")
        lines.append("Темы с наибольшим числом ошибок/разборов:")
        for name, cnt in topics[:5]:
            lines.append(f"• {h(name)} — {cnt}")

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=main_menu())
