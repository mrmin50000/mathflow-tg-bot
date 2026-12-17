from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from mathflow.bot.keyboards import main_menu, review_keyboard
from mathflow.db.models import AssignmentStatus, DailyAssignment, ProblemLog, ProblemStatus, TrackerStatus
from mathflow.db.session import SessionFactory
from mathflow.texts.utils import h
from mathflow.services.tracker_service import (
    get_current_tracker,
    get_due_reviews,
    get_error_topics,
    get_or_create_user,
    get_stats,
    today_moscow,
    update_streak_for_today,
    upsert_problem_log,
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
                await message.answer("Пока нет трекера. Создай его через «📚 Создать трекер».", reply_markup=main_menu())
                return
            tracker = await get_current_tracker(session, message.from_user.id)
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


REVIEW_STATUS_LABELS = {
    ProblemStatus.ERROR: "ошибка",
    ProblemStatus.SOLVED_WITH_HELP: "разбор",
    ProblemStatus.SKIPPED: "пропуск",
}


def _review_text(title: str, reviews: list[ProblemLog], topics: list[tuple[str, int]]) -> str:
    lines = ["🔁 <b>Работа над ошибками</b>", f"📚 {h(title)}", ""]
    if reviews:
        lines.append("Сегодня стоит повторить:")
        for log in reviews:
            topic = f" — {h(log.error_topic)}" if log.error_topic else ""
            status = REVIEW_STATUS_LABELS.get(log.status, "долг")
            lines.append(f"• №{log.problem_number} ({status}){topic}")
        lines.append("")
        lines.append("Реши снова и отметь результат кнопками ниже.")
    else:
        lines.append("На сегодня просроченных повторений нет.")

    if topics:
        lines.append("")
        lines.append("Темы с наибольшим числом ошибок/разборов:")
        for name, cnt in topics[:5]:
            lines.append(f"• {h(name)} — {cnt}")
    return "\n".join(lines)


def _review_markup(reviews: list[ProblemLog]):
    if not reviews:
        return None
    return review_keyboard([(log.id, log.problem_number) for log in reviews])


@router.message(Command("review"))
@router.message(F.text == "🔁 Повторение ошибок")
async def show_review(message: Message) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, message.from_user.id, message.from_user.username)
            tracker = await get_current_tracker(session, message.from_user.id)
            if not tracker:
                await message.answer("Пока нет трекера. Создай его через «📚 Создать трекер».", reply_markup=main_menu())
                return
            reviews = await get_due_reviews(session, tracker.id, today=today_moscow(), limit=10)
            topics = await get_error_topics(session, tracker.id, limit=10)
            title = tracker.textbook.title

    if not reviews and not topics:
        await message.answer(
            "Пока нет задач в красной зоне. Ошибки, разборы и пропуски будут попадать сюда.",
            reply_markup=main_menu(),
        )
        return

    await message.answer(
        _review_text(title, reviews, topics),
        parse_mode="HTML",
        reply_markup=_review_markup(reviews) or main_menu(),
    )


@router.callback_query(F.data.startswith("rev:"))
async def review_mark(callback: CallbackQuery) -> None:
    _, log_id_str, result = callback.data.split(":")
    log_id = int(log_id_str)
    resolved = result == "1"
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_current_tracker(session, callback.from_user.id)
            log = await session.get(ProblemLog, log_id)
            if not tracker or not log or log.tracker_id != tracker.id:
                await callback.answer("Задача не найдена", show_alert=True)
                return
            problem_number = log.problem_number
            await upsert_problem_log(
                session,
                user_id=callback.from_user.id,
                tracker=tracker,
                problem_number=problem_number,
                status=ProblemStatus.SOLVED_SELF if resolved else ProblemStatus.ERROR,
                error_topic=None,
            )
            if tracker.status == TrackerStatus.ACTIVE:
                res = await session.execute(
                    select(DailyAssignment).where(
                        DailyAssignment.tracker_id == tracker.id,
                        DailyAssignment.date == today_moscow(),
                    )
                )
                assignment = res.scalar_one_or_none()
                if assignment and assignment.status == AssignmentStatus.DONE:
                    await update_streak_for_today(session, callback.from_user.id, assignment)
            reviews = await get_due_reviews(session, tracker.id, today=today_moscow(), limit=10)
            topics = await get_error_topics(session, tracker.id, limit=10)
            title = tracker.textbook.title
            markup = _review_markup(reviews)
            text = _review_text(title, reviews, topics)

    await callback.answer(f"№{problem_number}: " + ("закрыто ✅" if resolved else "вернёмся через 2 дня"))
    if markup is None:
        await callback.message.edit_text(text, parse_mode="HTML")
    else:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
