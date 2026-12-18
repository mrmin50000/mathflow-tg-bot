from __future__ import annotations

import logging
import math
import time

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardRemove

from mathflow.bot.keyboards import cancel_keyboard, deadlines_keyboard, saying_keyboard
from mathflow.bot.states import NewDeadline
from mathflow.config import settings
from mathflow.formatting import now_local, parse_deadline
from mathflow.messages import (
    deadline_announcement_text,
    deadline_created_text,
    deadline_list_text,
)
from mathflow.opencode import generate_punishment
from mathflow.saying_storage import saying_storage
from mathflow.sayings import format_saying, generate_saying
from mathflow.storage import storage

logger = logging.getLogger(__name__)

router = Router()

_SAYING_COOLDOWN_SECONDS = 60
_saying_last_request: dict[int, float] = {}


def _saying_cooldown_left(chat_id: int, now: float | None = None) -> int:
    now = time.monotonic() if now is None else now
    last = _saying_last_request.get(chat_id)
    if last is None:
        return 0
    left = _SAYING_COOLDOWN_SECONDS - (now - last)
    return max(0, math.ceil(left)) if left > 0 else 0

START_TEXT = (
    "Бот для дедлайнов.\n\n"
    "/new — создать дедлайн\n"
    "/deadlines — активные дедлайны и удаление (работает в ЛС и в группе)\n"
    "/saying — придумать поговорку\n"
    "/cancel — отменить ввод\n\n"
    "Ежедневные напоминания и сообщения об окончании дедлайнов отправляются в групповой чат."
)


def _is_private(message: Message) -> bool:
    return message.chat.type == "private"


def _is_admin(user_id: int) -> bool:
    return user_id in settings.admin_id_set


def _is_admin_message(message: Message) -> bool:
    return _is_admin(message.from_user.id if message.from_user else 0)


async def _deny_if_not_admin(message: Message) -> bool:
    if _is_admin_message(message):
        return False
    await message.answer("Нет доступа. Этот бот только для администраторов.")
    return True


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        return
    await message.answer(START_TEXT)


@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        if _is_admin_message(message):
            await message.answer("Создать дедлайн можно в личке со мной: /new")
        return
    if await _deny_if_not_admin(message):
        return
    await state.clear()
    await state.set_state(NewDeadline.name)
    await message.answer(
        "Создаём дедлайн.\n\n"
        "Введи название (например: «Сдать ДЗ по матану»).\n"
        "Для отмены — /cancel или кнопка «Отмена».",
        reply_markup=cancel_keyboard(),
    )


@router.message(Command("cancel"))
@router.message(F.text == "Отмена")
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        return
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=ReplyKeyboardRemove())


@router.message(Command("deadlines"))
async def cmd_deadlines(message: Message) -> None:
    if _is_private(message):
        if await _deny_if_not_admin(message):
            return
    text, markup = await _render_list()
    await message.answer(text, reply_markup=markup)


@router.message(Command("saying"))
async def cmd_saying(message: Message) -> None:
    cooldown_left = _saying_cooldown_left(message.chat.id)
    if cooldown_left > 0:
        await message.answer(
            f"Поговорку можно заказать раз в минуту. Попробуй через {cooldown_left} сек."
        )
        return
    _saying_last_request[message.chat.id] = time.monotonic()
    saying_text = await generate_saying()
    record = await saying_storage.add(saying_text)
    await message.answer(
        format_saying(record.text),
        reply_markup=saying_keyboard(record.id),
    )


async def _render_list() -> tuple[str, InlineKeyboardMarkup | None]:
    deadlines = await storage.all()
    now = now_local()
    active = sorted(
        [d for d in deadlines if not d.expired_notified],
        key=lambda d: d.expires_at,
    )
    if not active:
        return "Нет активных дедлайнов. Создай новый: /new", None
    return deadline_list_text(active, now), deadlines_keyboard(active)


@router.callback_query(F.data.startswith("del:"))
async def delete_deadline(callback: CallbackQuery) -> None:
    if not _is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    _, id_str = callback.data.split(":", 1)
    try:
        deadline_id = int(id_str)
    except ValueError:
        await callback.answer("Некорректный дедлайн.", show_alert=True)
        return
    deleted = await storage.delete(deadline_id)
    text, markup = await _render_list()
    if callback.message is not None:
        try:
            await callback.message.edit_text(text, reply_markup=markup)
        except Exception:
            pass
    await callback.answer("Удалено" if deleted else "Уже удалено")


@router.callback_query(F.data.startswith("saying:"))
async def rate_saying(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3 or parts[1] not in ("like", "dislike"):
        await callback.answer("Некорректная кнопка.", show_alert=True)
        return
    action = parts[1]
    try:
        saying_id = int(parts[2])
    except ValueError:
        await callback.answer("Некорректная поговорка.", show_alert=True)
        return
    updated = await saying_storage.vote(saying_id, callback.from_user.id, action)
    if updated is None:
        await callback.answer("Поговорка не найдена.", show_alert=True)
        return
    markup = saying_keyboard(
        updated.id,
        likes=updated.likes,
        dislikes=updated.dislikes,
        user_vote=action,
    )
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=markup)
        except Exception:
            pass
    await callback.answer("Спасибо! 👍" if action == "like" else "Спасибо! 👎")


@router.message(NewDeadline.name)
async def new_deadline_name(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        await state.clear()
        return
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 200:
        await message.answer("Название должно быть от 2 до 200 символов. Попробуй ещё раз.")
        return
    await state.update_data(name=name)
    await state.set_state(NewDeadline.expires_at)
    await message.answer(
        "Когда дедлайн? Введи дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ\n"
        "Например: 20.12.2026 23:59",
        reply_markup=cancel_keyboard(),
    )


@router.message(NewDeadline.expires_at)
async def new_deadline_expires_at(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        await state.clear()
        return
    try:
        expires_at = parse_deadline(message.text or "")
    except ValueError:
        await message.answer("Не понял дату и время. Формат: ДД.ММ.ГГГГ ЧЧ:ММ (например 20.12.2026 23:59)")
        return
    if expires_at <= now_local():
        await message.answer("Это время уже в прошлом. Введи будущие дату и время.")
        return

    data = await state.get_data()
    name = data.get("name")
    if not name:
        await state.clear()
        await message.answer("Данные потерялись, начни заново: /new", reply_markup=ReplyKeyboardRemove())
        return

    await state.clear()
    await message.answer("Придумываю наказание…", reply_markup=ReplyKeyboardRemove())
    punishment = await generate_punishment(name, expires_at)
    deadline = await storage.add(name=name, expires_at=expires_at, punishment=punishment)
    if settings.group_chat_id:
        try:
            await message.bot.send_message(
                settings.group_chat_id,
                deadline_announcement_text(deadline),
            )
        except Exception:
            logger.exception("Failed to announce new deadline %s in group chat", deadline.id)
    else:
        logger.warning("GROUP_CHAT_ID не задан — уведомление о новом дедлайне не отправлено")
    await message.answer(deadline_created_text(deadline))
