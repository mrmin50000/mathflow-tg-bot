from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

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
