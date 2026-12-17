from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from mathflow.db.models import ProblemStatus
from mathflow.services.planner import WEEKDAY_RU


MENU_TEXTS = {
    "📚 Создать трекер",
    "📊 Моя статистика",
    "📅 Сегодня",
    "🔁 Повторение ошибок",
}


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📚 Создать трекер"), KeyboardButton(text="📊 Моя статистика")],
            [KeyboardButton(text="📅 Сегодня"), KeyboardButton(text="🔁 Повторение ошибок")],
        ],
        resize_keyboard=True,
    )


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]],
        resize_keyboard=True,
    )


def panic_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⚙️ Сдвинуть график", callback_data="resched:open")],
            [InlineKeyboardButton(text="➕ Учиться каждый день", callback_data="resched:everyday")],
        ]
    )


def onboarding_days_invalid_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗓 Изменить учебные дни", callback_data="onb:days")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="onb:cancel")],
        ]
    )


def review_keyboard(items: list[tuple[int, int]]) -> InlineKeyboardMarkup:
    """items: list of (problem_log_id, problem_number)."""
    rows = []
    for log_id, problem_number in items:
        rows.append(
            [
                InlineKeyboardButton(text=f"✅ №{problem_number}", callback_data=f"rev:{log_id}:1"),
                InlineKeyboardButton(text=f"❌ №{problem_number}", callback_data=f"rev:{log_id}:0"),
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def study_days_presets() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Будни (Пн-Пт)", callback_data="days:preset:weekdays")],
            [InlineKeyboardButton(text="Пн-Сб (6 дней)", callback_data="days:preset:mon_sat")],
            [InlineKeyboardButton(text="Каждый день", callback_data="days:preset:everyday")],
            [InlineKeyboardButton(text="Выбрать дни вручную", callback_data="days:manual")],
        ]
    )


def study_days_toggle(selected: set[int]) -> InlineKeyboardMarkup:
    rows = []
    row = []
    for i in range(7):
        mark = "✅" if i in selected else "▫️"
        row.append(InlineKeyboardButton(text=f"{mark} {WEEKDAY_RU[i]}", callback_data=f"days:toggle:{i}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text="Готово", callback_data="days:done")])
    rows.append([InlineKeyboardButton(text="Отмена", callback_data="days:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Создать", callback_data="onb:confirm"),
                InlineKeyboardButton(text="❌ Отмена", callback_data="onb:cancel"),
            ]
        ]
    )


def today_card_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Начать отчет", callback_data="report:start")],
            [InlineKeyboardButton(text="⚙️ Сдвинуть график", callback_data="resched:open")],
        ]
    )


def problem_status_keyboard(problem_number: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Сам", callback_data=f"p:{problem_number}:self"),
                InlineKeyboardButton(text="📖 Разобрал", callback_data=f"p:{problem_number}:help"),
            ],
            [
                InlineKeyboardButton(text="❌ Ошибка", callback_data=f"p:{problem_number}:err"),
                InlineKeyboardButton(text="⏭ Пропуск", callback_data=f"p:{problem_number}:skip"),
            ],
        ]
    )


def report_nav_keyboard(index: int, total: int) -> InlineKeyboardMarkup:
    buttons = []
    nav = []
    if index > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"report:nav:{index-1}"))
    nav.append(InlineKeyboardButton(text=f"{index+1}/{total}", callback_data="report:noop"))
    if index < total - 1:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"report:nav:{index+1}"))
    buttons.append(nav)
    buttons.append([InlineKeyboardButton(text="Готово", callback_data="report:done")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def topic_keyboard(suggestions: list[str]) -> InlineKeyboardMarkup:
    rows = []
    for i, t in enumerate(suggestions[:6]):
        label = t if len(t) <= 40 else t[:37] + "..."
        rows.append([InlineKeyboardButton(text=label, callback_data=f"topic:pick:{i}")])
    rows.append([InlineKeyboardButton(text="Пропустить тему", callback_data="topic:skip")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def reschedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📅 Изменить дедлайн", callback_data="resched:deadline")],
            [InlineKeyboardButton(text="🗓 Изменить учебные дни", callback_data="resched:days")],
            [InlineKeyboardButton(text="➕ Добавить выходные (Пн-Вс)", callback_data="resched:everyday")],
            [InlineKeyboardButton(text="Отмена", callback_data="resched:cancel")],
        ]
    )


def skip_topic_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Пропустить тему", callback_data="topic:skip")]]
    )
