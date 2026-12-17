from __future__ import annotations

from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from mathflow.bot.keyboards import (
    MENU_TEXTS,
    cancel_keyboard,
    confirm_keyboard,
    main_menu,
    onboarding_days_invalid_keyboard,
    study_days_presets,
    study_days_toggle,
)
from mathflow.bot.states import Onboarding
from mathflow.db.session import SessionFactory
from mathflow.services.planner import (
    CODE_BY_WEEKDAY,
    WEEKDAY_RU,
    calculate_daily_quota,
    format_study_days,
    is_study_day,
    parse_study_days,
    remaining_study_days,
)
from mathflow.services.tracker_service import create_tracker, get_or_create_user, today_moscow
from mathflow.texts.utils import count_ru, h

router = Router()

PRESETS = {
    "weekdays": "mon,tue,wed,thu,fri",
    "mon_sat": "mon,tue,wed,thu,fri,sat",
    "everyday": "mon,tue,wed,thu,fri,sat,sun",
}


def _parse_range(text: str) -> tuple[int, int]:
    # accepts "1-300", "1 300", "1..300"
    cleaned = text.replace("..", "-").replace("—", "-").replace("–", "-").replace(" ", "-")
    parts = [p for p in cleaned.split("-") if p.strip()]
    if len(parts) != 2:
        raise ValueError("bad range")
    start, end = int(parts[0]), int(parts[1])
    if start < 1 or end < start:
        raise ValueError("bad range")
    if end - start + 1 > 20000:
        raise ValueError("too big")
    return start, end


def _parse_deadline(text: str):
    text = text.strip()
    for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("bad date")


@router.message(Command("new"))
@router.message(F.text == "📚 Создать трекер")
async def start_onboarding(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Onboarding.title)
    await message.answer(
        "Создаём трекер.\n\n"
        "Как называется учебник/курс? (например: «Демидович, матан»)\n"
        "Для отмены нажми «Отмена».",
        reply_markup=cancel_keyboard(),
    )


@router.message(Onboarding.title, ~F.text.in_(MENU_TEXTS))
async def onboarding_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2 or len(title) > 200:
        await message.answer("Название слишком короткое или длинное. Введи название учебника.")
        return
    await state.update_data(title=title)
    await state.set_state(Onboarding.range)
    await message.answer(
        "Теперь диапазон задач, который нужно пройти.\n"
        "Формат: <code>1-300</code> (начало-конец).",
        parse_mode="HTML",
    )


@router.message(Onboarding.range, ~F.text.in_(MENU_TEXTS))
async def onboarding_range(message: Message, state: FSMContext) -> None:
    try:
        start, end = _parse_range(message.text or "")
    except Exception:
        await message.answer("Не понял диапазон. Пример: <code>1-300</code>", parse_mode="HTML")
        return
    await state.update_data(problem_start=start, problem_end=end)
    await state.set_state(Onboarding.deadline)
    await message.answer(
        "Когда дедлайн? Введи дату в формате <code>ДД.ММ.ГГГГ</code> (например 15.01.2027).",
        parse_mode="HTML",
    )


@router.message(Onboarding.deadline, ~F.text.in_(MENU_TEXTS))
async def onboarding_deadline(message: Message, state: FSMContext) -> None:
    try:
        deadline = _parse_deadline(message.text or "")
    except Exception:
        await message.answer("Не понял дату. Формат: <code>ДД.ММ.ГГГГ</code>", parse_mode="HTML")
        return
    today = today_moscow()
    if deadline < today:
        await message.answer("Дедлайн уже в прошлом. Введи будущую дату.")
        return
    await state.update_data(deadline=deadline.isoformat())
    await state.set_state(Onboarding.study_days)
    await message.answer("Сколько дней в неделю занимаемся?", reply_markup=study_days_presets())


@router.callback_query(Onboarding.study_days, F.data.startswith("days:preset:"))
async def onboarding_days_preset(callback: CallbackQuery, state: FSMContext) -> None:
    preset = callback.data.split(":")[-1]
    days = PRESETS.get(preset)
    if not days:
        await callback.answer("Неизвестный вариант", show_alert=True)
        return
    await state.update_data(study_days=days)
    await _show_confirmation(callback.message, state)
    await callback.answer()


@router.callback_query(Onboarding.study_days, F.data == "days:manual")
async def onboarding_days_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(selected_days="0,1,2,3,4")  # default weekdays
    selected = {0, 1, 2, 3, 4}
    await callback.message.edit_text("Выбери учебные дни:", reply_markup=study_days_toggle(selected))
    await callback.answer()


@router.callback_query(Onboarding.study_days, F.data.startswith("days:toggle:"))
async def onboarding_days_toggle(callback: CallbackQuery, state: FSMContext) -> None:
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


@router.callback_query(Onboarding.study_days, F.data == "days:done")
async def onboarding_days_done(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected_raw = data.get("selected_days", "")
    selected = [int(x) for x in selected_raw.split(",") if x.strip() != ""]
    if not selected:
        await callback.answer("Выбери хотя бы один день.", show_alert=True)
        return
    # convert indices to codes
    codes = [CODE_BY_WEEKDAY[i] for i in sorted(selected)]
    await state.update_data(study_days=",".join(codes))
    await _show_confirmation(callback.message, state)
    await callback.answer()


@router.callback_query(Onboarding.study_days, F.data == "days:cancel")
async def onboarding_days_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Создание трекера отменено.")
    await callback.message.answer("Меню:", reply_markup=main_menu())
    await callback.answer()


async def _show_confirmation(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    title = data["title"]
    start = data["problem_start"]
    end = data["problem_end"]
    deadline = data["deadline"]
    study_days = data["study_days"]
    total = end - start + 1
    # rough quota preview
    from datetime import date

    d = date.fromisoformat(deadline)
    today = today_moscow()
    days_left = remaining_study_days(today, d, study_days, include_today=is_study_day(today, study_days))
    if days_left <= 0:
        await state.set_state(Onboarding.confirm)
        await message.edit_text(
            "⚠️ До дедлайна не осталось ни одного учебного дня при выбранном графике.\n\n"
            f"📅 Дедлайн: {d.strftime('%d.%m.%Y')}\n"
            f"🗓 Учебные дни: {format_study_days(study_days)}\n\n"
            "Добавь учебные дни или выбери дедлайн позже.",
            parse_mode="HTML",
            reply_markup=onboarding_days_invalid_keyboard(),
        )
        return
    quota = calculate_daily_quota(total, days_left)
    await state.set_state(Onboarding.confirm)
    await message.edit_text(
        "Проверь трекер:\n\n"
        f"📚 Учебник: <b>{h(title)}</b>\n"
        f"🔢 Задачи: №{start}–{end} ({count_ru(total, 'задача', 'задачи', 'задач')})\n"
        f"📅 Дедлайн: {d.strftime('%d.%m.%Y')}\n"
        f"🗓 Учебные дни: {format_study_days(study_days)}\n"
        f"📌 Учебных дней осталось: {days_left}\n"
        f"🎯 Примерная норма: ~{count_ru(quota, 'задача', 'задачи', 'задач')} в учебный день\n\n"
        "Создаём?",
        parse_mode="HTML",
        reply_markup=confirm_keyboard(),
    )


@router.callback_query(Onboarding.confirm, F.data == "onb:days")
async def onboarding_back_to_days(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(Onboarding.study_days)
    await callback.message.edit_text("Сколько дней в неделю занимаемся?", reply_markup=study_days_presets())
    await callback.answer()


@router.callback_query(Onboarding.confirm, F.data == "onb:confirm")
async def onboarding_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not all(k in data for k in ("title", "problem_start", "problem_end", "deadline", "study_days")):
        await state.clear()
        await callback.answer("Данные устарели, начни заново: /new", show_alert=True)
        return
    deadline_date = datetime.fromisoformat(data["deadline"]).date()
    today = today_moscow()
    days_left = remaining_study_days(
        today, deadline_date, data["study_days"], include_today=is_study_day(today, data["study_days"])
    )
    if deadline_date < today or days_left <= 0:
        await state.set_state(Onboarding.study_days)
        await callback.message.edit_text(
            "⚠️ При таком графике до дедлайна не осталось учебных дней. Выбери другие дни или другой дедлайн (/new).",
            reply_markup=study_days_presets(),
        )
        await callback.answer()
        return
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, callback.from_user.id, callback.from_user.username)
            tracker = await create_tracker(
                session,
                user_id=callback.from_user.id,
                title=data["title"],
                problem_start=int(data["problem_start"]),
                problem_end=int(data["problem_end"]),
                deadline=deadline_date,
                study_days=data["study_days"],
            )
            quota = tracker.daily_quota
    await state.clear()
    await callback.message.edit_text(
        "Трекер создан! ✅\n\n"
        f"📚 {h(data['title'])}\n"
        f"Норма: ~{count_ru(quota, 'задача', 'задачи', 'задач')} в учебный день.\n\n"
        "Нажми «📅 Сегодня», чтобы увидеть план на сегодня.",
        parse_mode="HTML",
    )
    await callback.message.answer("Меню:", reply_markup=main_menu())
    await callback.answer()


@router.callback_query(Onboarding.confirm, F.data == "onb:cancel")
async def onboarding_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("Создание трекера отменено.")
    await callback.message.answer("Меню:", reply_markup=main_menu())
    await callback.answer()
