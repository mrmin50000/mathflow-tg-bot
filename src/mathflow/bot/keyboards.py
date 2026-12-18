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


def saying_keyboard(
    saying_id: int,
    likes: int = 0,
    dislikes: int = 0,
    user_vote: str | None = None,
) -> InlineKeyboardMarkup:
    like_mark = "✅ " if user_vote == "like" else ""
    dislike_mark = "✅ " if user_vote == "dislike" else ""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{like_mark}👍 Нравится ({likes})",
                    callback_data=f"saying:like:{saying_id}",
                ),
                InlineKeyboardButton(
                    text=f"{dislike_mark}👎 Не нравится ({dislikes})",
                    callback_data=f"saying:dislike:{saying_id}",
                ),
            ]
        ]
    )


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
