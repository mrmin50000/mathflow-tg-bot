from __future__ import annotations

from datetime import date, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from mathflow.bot.keyboards import (
    main_menu,
    problem_status_keyboard,
    report_nav_keyboard,
    reschedule_keyboard,
    skip_topic_keyboard,
    study_days_presets,
    study_days_toggle,
    today_card_keyboard,
    topic_keyboard,
)
from mathflow.bot.states import Report, Reschedule
from mathflow.db.session import SessionFactory
from mathflow.db.models import AssignmentStatus, ProblemStatus
from mathflow.services.planner import (
    CODE_BY_WEEKDAY,
    WEEKDAY_RU_FULL,
    estimate_minutes,
    format_study_days,
)
from mathflow.texts.utils import h
from mathflow.services.tracker_service import (
    get_active_tracker,
    get_day_logs,
    get_due_reviews,
    get_error_topics,
    get_or_create_today_assignment,
    get_or_create_user,
    get_stats,
    reschedule_tracker,
    today_moscow,
    update_streak_for_today,
    upsert_problem_log,
)

router = Router()

STATUS_LABELS = {
    ProblemStatus.SOLVED_SELF: "✅ решено",
    ProblemStatus.SOLVED_WITH_HELP: "📖 разобрано",
    ProblemStatus.ERROR: "❌ ошибка",
    ProblemStatus.SKIPPED: "⏭ пропуск",
}

STATUS_MAP = {
    "self": ProblemStatus.SOLVED_SELF,
    "help": ProblemStatus.SOLVED_WITH_HELP,
    "err": ProblemStatus.ERROR,
    "skip": ProblemStatus.SKIPPED,
}


def _format_today_card(*, title: str, deadline: date, assignment, today: date) -> str:
    days_left = (deadline - today).days
    weekday = WEEKDAY_RU_FULL[today.weekday()]
    date_str = today.strftime("%d.%m.%Y")
    est = estimate_minutes(assignment.planned_count)
    return (
        f"📅 {weekday}, {date_str}. До дедлайна {days_left} дн.\n"
        f"📚 <b>{h(title)}</b>\n\n"
        f"Твоя миссия на сегодня: №{assignment.problem_from}–{assignment.problem_to} "
        f"({assignment.planned_count} задач).\n"
        f"Прогноз времени: ~{est} мин.\n"
        f"Прогресс по сегодняшней квоте: {assignment.completed_count}/{assignment.planned_count}."
    )


async def _load_today(user_id: int):
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, user_id)
            if not tracker:
                return None, None
            assignment = await get_or_create_today_assignment(session, tracker)
            # refresh tracker data for display
            title = tracker.textbook.title
            deadline = tracker.deadline_date
            # detach-safe copies
            return (
                {
                    "tracker_id": tracker.id,
                    "title": title,
                    "deadline": deadline,
                    "problem_start": tracker.problem_start,
                    "problem_end": tracker.problem_end,
                },
                assignment,
            )


@router.message(Command("today"))
@router.message(F.text == "📅 Сегодня")
async def show_today(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, message.from_user.id, message.from_user.username)
            tracker = await get_active_tracker(session, message.from_user.id)
            if not tracker:
                await message.answer("Сначала создай трекер: 📚 Создать трекер", reply_markup=main_menu())
                return
            assignment = await get_or_create_today_assignment(session, tracker)
            if not assignment:
                await message.answer(
                    f"🎉 По учебнику «{h(tracker.textbook.title)}» все задачи закрыты! Создай новый трекер, если нужно.",
                    reply_markup=main_menu(),
                )
                return
            text = _format_today_card(title=tracker.textbook.title, deadline=tracker.deadline_date, assignment=assignment, today=today_moscow())
    await message.answer(text, parse_mode="HTML", reply_markup=today_card_keyboard())


def _report_text(problem_number: int, index: int, total: int, logs: dict[int, object], problem_from: int, problem_to: int) -> str:
    lines = [f"📝 <b>Отчёт по задачам</b> (№{problem_from}–{problem_to})\n"]
    # show a small window around current problem
    start = max(problem_from, problem_number - 2)
    end = min(problem_to, problem_number + 2)
    for n in range(start, end + 1):
        log = logs.get(n)
        mark = STATUS_LABELS.get(log.status, "▫️ не отмечено") if log else "▫️ не отмечено"
        pointer = "👉 " if n == problem_number else "   "
        lines.append(f"{pointer}№{n} — {mark}")
    lines.append("")
    lines.append(f"Текущая задача: <b>№{problem_number}</b>")
    lines.append("Выбери статус:")
    return "\n".join(lines)


async def _render_report_message(message: Message, user_id: int, index: int, *, edit: bool) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, user_id)
            if not tracker:
                text = "Нет активного трекера."
                if edit:
                    await message.edit_text(text)
                else:
                    await message.answer(text, reply_markup=main_menu())
                return
            assignment = await get_or_create_today_assignment(session, tracker)
            if not assignment:
                text = "На сегодня нет задач (всё закрыто или трекер завершён)."
                if edit:
                    await message.edit_text(text)
                else:
                    await message.answer(text, reply_markup=main_menu())
                return
            problems = list(range(assignment.problem_from, assignment.problem_to + 1))
            if not problems:
                text = "На сегодня нет задач."
                if edit:
                    await message.edit_text(text)
                else:
                    await message.answer(text)
                return
            index = max(0, min(index, len(problems) - 1))
            problem_number = problems[index]
            logs = await get_day_logs(session, tracker.id, assignment.problem_from, assignment.problem_to)
            text = _report_text(problem_number, index, len(problems), logs, assignment.problem_from, assignment.problem_to)

    # Build keyboard: status buttons + nav
    kb = problem_status_keyboard(problem_number)
    nav = report_nav_keyboard(index, len(problems))
    # merge keyboards
    merged = InlineKeyboardMarkup(inline_keyboard=kb.inline_keyboard + nav.inline_keyboard)
    if edit:
        await message.edit_text(text, parse_mode="HTML", reply_markup=merged)
    else:
        await message.answer(text, parse_mode="HTML", reply_markup=merged)


@router.callback_query(F.data == "report:start")
async def report_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _render_report_message(callback.message, callback.from_user.id, 0, edit=True)
    await callback.answer()


@router.callback_query(F.data.startswith("report:nav:"))
async def report_nav(callback: CallbackQuery, state: FSMContext) -> None:
    index = int(callback.data.split(":")[-1])
    await _render_report_message(callback.message, callback.from_user.id, index, edit=True)
    await callback.answer()


@router.callback_query(F.data == "report:noop")
async def report_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data.startswith("p:"))
async def problem_status(callback: CallbackQuery, state: FSMContext) -> None:
    # format: p:{problem_number}:{action}
    _, num_str, action = callback.data.split(":")
    problem_number = int(num_str)
    status = STATUS_MAP.get(action)
    if not status:
        await callback.answer("Неизвестный статус", show_alert=True)
        return

    if status in (ProblemStatus.ERROR, ProblemStatus.SOLVED_WITH_HELP):
        # record status now, then ask topic
        async with SessionFactory() as session:
            async with session.begin():
                tracker = await get_active_tracker(session, callback.from_user.id)
                if not tracker:
                    await callback.answer("Нет активного трекера", show_alert=True)
                    return
                await upsert_problem_log(
                    session,
                    user_id=callback.from_user.id,
                    tracker=tracker,
                    problem_number=problem_number,
                    status=status,
                    error_topic=None,
                )
                suggestions = [t for t, _ in await get_error_topics(session, tracker.id, limit=6)]
        await state.set_state(Report.waiting_topic)
        await state.update_data(
            pending_problem=problem_number,
            pending_status=action,
            topic_suggestions=suggestions,
        )
        await callback.message.edit_text(
            f"Задача №{problem_number} отмечена как «{STATUS_LABELS[status]}».\n\n"
            "К какой теме относится эта задача/ошибка? Напиши тему сообщением или выбери из недавних.\n"
            "Можно пропустить.",
            parse_mode="HTML",
            reply_markup=topic_keyboard(suggestions) if suggestions else skip_topic_keyboard(),
        )
        await callback.answer()
        return

    # self or skip - record and refresh
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, callback.from_user.id)
            if not tracker:
                await callback.answer("Нет активного трекера", show_alert=True)
                return
            await upsert_problem_log(
                session,
                user_id=callback.from_user.id,
                tracker=tracker,
                problem_number=problem_number,
                status=status,
                error_topic=None,
            )
            assignment = await get_or_create_today_assignment(session, tracker)
            if assignment and assignment.status == AssignmentStatus.DONE:
                user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
                # need to reload user inside session context for streak update
                from sqlalchemy import select
                from mathflow.db.models import User
                res = await session.execute(select(User).where(User.id == callback.from_user.id))
                db_user = res.scalar_one()
                await update_streak_for_today(session, db_user, assignment)
            # compute index of this problem in assignment
            idx = 0
            if assignment:
                idx = max(0, min(problem_number - assignment.problem_from, assignment.planned_count - 1))

    # show next problem
    next_index = idx + 1
    await _render_report_message(callback.message, callback.from_user.id, next_index, edit=True)
    await callback.answer("Сохранено")


async def _apply_topic_and_return(message: Message, state: FSMContext, user_id: int, topic: str | None) -> None:
    data = await state.get_data()
    problem_number = data.get("pending_problem")
    action = data.get("pending_status")
    if not problem_number or not action:
        await state.clear()
        await message.answer("Не нашёл задачу для темы. Открой отчёт заново.", reply_markup=main_menu())
        return
    status = STATUS_MAP[action]
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, user_id)
            if not tracker:
                await state.clear()
                await message.answer("Нет активного трекера.", reply_markup=main_menu())
                return
            await upsert_problem_log(
                session,
                user_id=user_id,
                tracker=tracker,
                problem_number=int(problem_number),
                status=status,
                error_topic=topic,
            )
            assignment = await get_or_create_today_assignment(session, tracker)
            if assignment and assignment.status == AssignmentStatus.DONE:
                from sqlalchemy import select
                from mathflow.db.models import User
                res = await session.execute(select(User).where(User.id == user_id))
                db_user = res.scalar_one()
                await update_streak_for_today(session, db_user, assignment)
            idx = 0
            if assignment:
                idx = max(0, min(int(problem_number) - assignment.problem_from, assignment.planned_count - 1))
    await state.clear()
    # send refreshed report as new message (simpler than editing after text input)
    await message.answer(f"Тема сохранена: {h(topic) if topic else 'без темы'}")
    # render report
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, user_id)
            if not tracker or not await get_or_create_today_assignment(session, tracker):
                await message.answer("На сегодня задач больше нет.", reply_markup=main_menu())
                return
    # show next
    # We need a Message-like target to edit; but we have a user message. Easier send new.
    # Create a fake render by sending a new message.
    # We'll use a helper that sends.
    await _render_report_message_new(message, user_id, idx + 1)


async def _render_report_message_new(message: Message, user_id: int, index: int) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, user_id)
            if not tracker:
                await message.answer("Нет активного трекера.", reply_markup=main_menu())
                return
            assignment = await get_or_create_today_assignment(session, tracker)
            if not assignment:
                await message.answer("На сегодня нет задач (всё закрыто).", reply_markup=main_menu())
                return
            problems = list(range(assignment.problem_from, assignment.problem_to + 1))
            index = max(0, min(index, len(problems) - 1))
            problem_number = problems[index]
            logs = await get_day_logs(session, tracker.id, assignment.problem_from, assignment.problem_to)
            text = _report_text(problem_number, index, len(problems), logs, assignment.problem_from, assignment.problem_to)
    kb = problem_status_keyboard(problem_number)
    nav = report_nav_keyboard(index, len(problems))
    merged = InlineKeyboardMarkup(inline_keyboard=kb.inline_keyboard + nav.inline_keyboard)
    await message.answer(text, parse_mode="HTML", reply_markup=merged)


@router.callback_query(Report.waiting_topic, F.data.startswith("topic:pick:"))
async def topic_pick(callback: CallbackQuery, state: FSMContext) -> None:
    # We need to map index to suggestion. Simpler: store suggestions in state when asking.
    # But we didn't store them. We'll handle by parsing the button text isn't possible.
    # Workaround: store suggestions in state.
    data = await state.get_data()
    suggestions = data.get("topic_suggestions", [])
    try:
        idx = int(callback.data.split(":")[-1])
        topic = suggestions[idx]
    except Exception:
        topic = None
    await callback.answer()
    await _apply_topic_and_return(callback.message, state, callback.from_user.id, topic)


@router.callback_query(Report.waiting_topic, F.data == "topic:skip")
async def topic_skip(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await _apply_topic_and_return(callback.message, state, callback.from_user.id, None)


@router.message(Report.waiting_topic)
async def topic_text(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) > 100:
        topic = topic[:100]
    await _apply_topic_and_return(message, state, message.from_user.id, topic or None)


@router.callback_query(F.data == "report:done")
async def report_done(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, callback.from_user.id)
            if not tracker:
                await callback.message.edit_text("Нет активного трекера.")
                await callback.answer()
                return
            assignment = await get_or_create_today_assignment(session, tracker)
            stats = await get_stats(session, callback.from_user.id)
            # ensure streak updated if done
            if assignment and assignment.status == AssignmentStatus.DONE:
                from sqlalchemy import select
                from mathflow.db.models import User
                res = await session.execute(select(User).where(User.id == callback.from_user.id))
                db_user = res.scalar_one()
                await update_streak_for_today(session, db_user, assignment)
                stats = await get_stats(session, callback.from_user.id)

    if not assignment or not stats:
        await callback.message.edit_text("Нет данных по сегодняшнему дню.")
        await callback.answer()
        return

    remaining_today = max(0, assignment.planned_count - assignment.completed_count)
    status_line = "✅ Квота на сегодня закрыта!" if assignment.status == AssignmentStatus.DONE else f"Осталось по квоте: {remaining_today} задач(и)."
    await callback.message.edit_text(
        f"📝 Отчёт сохранён.\n\n"
        f"{status_line}\n"
        f"Прогресс: {stats.done}/{stats.total} (осталось {stats.remaining})\n"
        f"🔥 Серия: {stats.streak} дн. (лучшее: {stats.best_streak})",
    )
    await callback.message.answer("Меню:", reply_markup=main_menu())
    await callback.answer()


# --- Reschedule ---

@router.callback_query(F.data == "resched:open")
async def resched_open(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Reschedule.choosing)
    await callback.message.edit_text("Что меняем в графике?", reply_markup=reschedule_keyboard())
    await callback.answer()


@router.callback_query(Reschedule.choosing, F.data == "resched:cancel")
async def resched_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Ок, график без изменений.")
    await callback.answer()


@router.callback_query(Reschedule.choosing, F.data == "resched:deadline")
async def resched_deadline(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Reschedule.new_deadline)
    await callback.message.edit_text("Введи новый дедлайн в формате <code>ДД.ММ.ГГГГ</code>:", parse_mode="HTML")
    await callback.answer()


@router.message(Reschedule.new_deadline)
async def resched_deadline_input(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    try:
        for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
            try:
                new_deadline = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue
        else:
            raise ValueError
    except Exception:
        await message.answer("Не понял дату. Формат: <code>ДД.ММ.ГГГГ</code>", parse_mode="HTML")
        return
    if new_deadline < today_moscow():
        await message.answer("Дедлайн уже в прошлом. Введи будущую дату.")
        return
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, message.from_user.id)
            if not tracker:
                await message.answer("Нет активного трекера.", reply_markup=main_menu())
                await state.clear()
                return
            await reschedule_tracker(session, tracker, new_deadline=new_deadline)
            quota = tracker.daily_quota
            deadline = tracker.deadline_date
    await state.clear()
    await message.answer(
        f"Дедлайн обновлён: {deadline.strftime('%d.%m.%Y')}\n"
        f"Новая норма: ~{quota} задач в учебный день.",
        reply_markup=main_menu(),
    )


@router.callback_query(Reschedule.choosing, F.data == "resched:days")
async def resched_days(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Reschedule.new_study_days)
    await state.update_data(selected_days="0,1,2,3,4")
    await callback.message.edit_text("Выбери учебные дни:", reply_markup=study_days_toggle({0,1,2,3,4}))
    await callback.answer()


@router.callback_query(Reschedule.choosing, F.data == "resched:everyday")
async def resched_everyday(callback: CallbackQuery, state: FSMContext) -> None:
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, callback.from_user.id)
            if not tracker:
                await callback.message.edit_text("Нет активного трекера.")
                await state.clear()
                await callback.answer()
                return
            await reschedule_tracker(session, tracker, new_study_days="mon,tue,wed,thu,fri,sat,sun")
            quota = tracker.daily_quota
    await state.clear()
    await callback.message.edit_text(f"Готово. Теперь занятия каждый день. Новая норма: ~{quota} задач в учебный день.")
    await callback.answer()


@router.callback_query(Reschedule.new_study_days, F.data.startswith("days:toggle:"))
async def resched_days_toggle(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected_raw = data.get("selected_days", "")
    selected = {int(x) for x in selected_raw.split(",") if x.strip() != ""}
    day = int(callback.data.split(":")[-1])
    if day in selected:
        selected.remove(day)
    else:
        selected.add(day)
    await state.update_data(selected_days=",".join(str(x) for x in sorted(selected)))
    await callback.message.edit_reply_markup(reply_markup=study_days_toggle(selected))
    await callback.answer()


@router.callback_query(Reschedule.new_study_days, F.data == "days:done")
async def resched_days_done(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected_raw = data.get("selected_days", "")
    selected = [int(x) for x in selected_raw.split(",") if x.strip() != ""]
    if not selected:
        await callback.answer("Выбери хотя бы один день.", show_alert=True)
        return
    codes = [CODE_BY_WEEKDAY[i] for i in sorted(selected)]
    days_str = ",".join(codes)
    async with SessionFactory() as session:
        async with session.begin():
            tracker = await get_active_tracker(session, callback.from_user.id)
            if not tracker:
                await callback.message.edit_text("Нет активного трекера.")
                await state.clear()
                await callback.answer()
                return
            await reschedule_tracker(session, tracker, new_study_days=days_str)
            quota = tracker.daily_quota
    await state.clear()
    await callback.message.edit_text(
        f"Учебные дни обновлены: {format_study_days(days_str)}\n"
        f"Новая норма: ~{quota} задач в учебный день."
    )
    await callback.answer()


@router.callback_query(Reschedule.new_study_days, F.data == "days:cancel")
async def resched_days_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Ок, график без изменений.")
    await callback.answer()
