from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from mathflow.quiz import OPTION_LETTERS, Quiz
from mathflow.storage import Deadline


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Отмена")]],
        resize_keyboard=True,
    )


def _short(text: str, limit: int = 30) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def deadlines_keyboard(deadlines: list[Deadline]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"🗑 Удалить: {_short(deadline.name)}",
                callback_data=f"del:{deadline.id}",
            )
        ]
        for deadline in deadlines
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def quiz_keyboard(quiz: Quiz) -> InlineKeyboardMarkup:
    rows = []
    for start in (0, 2):
        row = [
            InlineKeyboardButton(
                text=f"{OPTION_LETTERS[index]}) {_short(quiz.options[index], 22)}",
                callback_data=f"quiz:{quiz.id}:{index}",
            )
            for index in range(start, start + 2)
        ]
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def drill_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💡 Подсказка", callback_data="drill:hint"),
                InlineKeyboardButton(text="⏭ Пропустить", callback_data="drill:skip"),
            ]
        ]
    )
