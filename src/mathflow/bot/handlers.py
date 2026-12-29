from __future__ import annotations

import logging
import time
from collections import deque

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardRemove,
)

from mathflow.ai import chat_completion
from mathflow.bot.keyboards import (
    cancel_keyboard,
    deadlines_keyboard,
    drill_keyboard,
    quiz_keyboard,
)
from mathflow.bot.states import Drill, NewDeadline
from mathflow.config import settings
from mathflow.drill import (
    DrillSession,
    check_drill_answer,
    format_summary,
    format_task_text,
    generate_drill_tasks,
)
from mathflow.formatting import now_local, parse_deadline
from mathflow.messages import (
    deadline_announcement_text,
    deadline_created_text,
    deadline_list_text,
)
from mathflow.opencode import generate_punishment
from mathflow.quiz import (
    OPTION_LETTERS,
    create_quiz,
    format_quiz_text,
    pick_quiz_topic,
    quiz_storage,
)
from mathflow.storage import storage

logger = logging.getLogger(__name__)

router = Router()

HELP_TEXT = (
    "Бот для дедлайнов.\n\n"
    "/new — создать дедлайн (ЛС, админ)\n"
    "/deadlines — активные дедлайны и удаление (ЛС и группа)\n"
    "/quiz — получить новый теоретический квиз по текущей теме\n"
    "/ask <вопрос> — задать вопрос модели\n"
    "/drill <тема> [уровень] — тренажёр задач\n"
    "/quiztop — рейтинг квизов\n"
    "/help — эта справка\n"
    "/cancel — отменить ввод\n\n"
    "Ежедневные напоминания, квиз дня и сообщения об окончании дедлайнов отправляются в групповой чат."
)

START_TEXT = HELP_TEXT

ASK_SYSTEM_PROMPT = (
    "Ты полезный ассистент. Ответь на любой вопрос пользователя по существу, кратко, "
    "в 4–5 предложениях. Без длинных списков, вступлений и воды. Если вопрос требует фактов — отвечай точно."
    "Если тебя оскорбляют, посылают нахуй или обзывают матом или без мата, то отвечай агрессивно с оскорблениями"
)

_ASK_WINDOW_SECONDS = 600
_ASK_MAX_REQUESTS = 5
_ask_requests: dict[int, deque[float]] = {}

_DRILL_LEVELS = {
    "легкий": "лёгкий",
    "лёгкий": "лёгкий",
    "средний": "средний",
    "сложный": "сложный",
}
_drill_sessions: dict[tuple[int, int], DrillSession] = {}

_QUIZ_COOLDOWN_SECONDS = 60
_quiz_last_request: dict[int, float] = {}


def _quiz_cooldown_left(chat_id: int, now: float | None = None) -> int:
    now = time.monotonic() if now is None else now
    last = _quiz_last_request.get(chat_id)
    if last is None:
        return 0
    left = _QUIZ_COOLDOWN_SECONDS - (now - last)
    return max(0, int(left) + 1) if left > 0 else 0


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


def _ask_retry_after(user_id: int, now: float | None = None) -> int:
    now = time.monotonic() if now is None else now
    queue = _ask_requests.setdefault(user_id, deque())
    while queue and now - queue[0] >= _ASK_WINDOW_SECONDS:
        queue.popleft()
    if len(queue) >= _ASK_MAX_REQUESTS:
        return max(1, int(_ASK_WINDOW_SECONDS - (now - queue[0])) + 1)
    return 0


def _record_ask(user_id: int, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    _ask_requests.setdefault(user_id, deque()).append(now)


async def _typing(message: Message) -> None:
    try:
        await message.bot.send_chat_action(message.chat.id, "typing")
    except Exception:
        pass


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        return
    await message.answer(START_TEXT)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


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
    if _is_private(message):
        if await _deny_if_not_admin(message):
            return
    elif await state.get_state() is None:
        return
    await state.clear()
    if message.from_user:
        _drill_sessions.pop((message.chat.id, message.from_user.id), None)
    await message.answer(
        "Действие отменено.",
        reply_markup=ReplyKeyboardRemove() if _is_private(message) else None,
    )


@router.message(Command("deadlines"))
async def cmd_deadlines(message: Message) -> None:
    if _is_private(message):
        if await _deny_if_not_admin(message):
            return
    text, markup = await _render_list()
    await message.answer(text, reply_markup=markup)


@router.message(Command("quiz"))
async def cmd_quiz(message: Message) -> None:
    chat_id = message.chat.id
    cooldown_left = _quiz_cooldown_left(chat_id)
    if cooldown_left:
        await message.answer(f"Новый квиз можно запросить через {cooldown_left} сек.")
        return
    topic = await pick_quiz_topic()
    if not topic:
        await message.answer(
            "Нет активных дедлайнов с темой. Создай дедлайн через /new."
        )
        return
    _quiz_last_request[chat_id] = time.monotonic()
    await _typing(message)
    quiz = await create_quiz(topic)
    if quiz is None:
        _quiz_last_request.pop(chat_id, None)
        await message.answer("Не получилось сгенерировать квиз. Попробуй позже.")
        return
    await message.answer(format_quiz_text(quiz), reply_markup=quiz_keyboard(quiz))


@router.message(Command("ask"))
async def cmd_ask(message: Message) -> None:
    if not message.from_user:
        return
    retry_after = _ask_retry_after(message.from_user.id)
    if retry_after:
        await message.answer(
            f"Слишком много вопросов подряд. Попробуй через {retry_after} сек."
        )
        return
    parts = (message.text or "").split(maxsplit=1)
    question = parts[1].strip() if len(parts) > 1 else ""
    if not question:
        await message.answer(
            "Напиши вопрос после команды. Например:\n/ask объясни теорему о среднем"
        )
        return
    _record_ask(message.from_user.id)
    await _typing(message)
    answer = await chat_completion(
        [
            {"role": "system", "content": ASK_SYSTEM_PROMPT},
            {"role": "user", "content": question[:2000]},
        ],
        temperature=0.4,
    )
    if not answer:
        await message.answer(
            "Не получилось получить ответ у модели. Попробуй чуть позже."
        )
        return
    await message.answer(answer[:4000])


@router.message(Command("quiztop"))
async def cmd_quiztop(message: Message) -> None:
    rows = await quiz_storage.top(10)
    if not rows:
        await message.answer("Пока никто не отвечал на квизы.")
        return
    lines = ["🏆 Рейтинг квизов:", ""]
    for index, (name, correct, total) in enumerate(rows, 1):
        lines.append(f"{index}. {name} — {correct} из {total} верно")
    await message.answer("\n".join(lines))


@router.message(Command("drill"))
async def cmd_drill(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    parts = (message.text or "").split(maxsplit=1)
    raw_args = parts[1].strip() if len(parts) > 1 else ""
    if not raw_args:
        await message.answer(
            "Напиши тему и, при желании, уровень сложности:\n"
            "/drill интегралы\n"
            "/drill пределы сложный"
        )
        return
    level = "средний"
    topic = raw_args
    tokens = raw_args.rsplit(maxsplit=1)
    if len(tokens) == 2 and tokens[1].lower() in _DRILL_LEVELS:
        topic, level = tokens[0].strip(), _DRILL_LEVELS[tokens[1].lower()]
    if len(topic) < 2:
        await message.answer("Тема слишком короткая. Например: /drill интегралы")
        return

    key = (message.chat.id, message.from_user.id)
    if key in _drill_sessions:
        await message.answer(
            "У тебя уже идёт тренировка. Ответь на текущую задачу или нажми /cancel."
        )
        return

    await _typing(message)
    tasks = await generate_drill_tasks(topic, level)
    if not tasks:
        await message.answer("Не получилось сгенерировать задачи. Попробуй чуть позже.")
        return
    session = DrillSession(
        chat_id=message.chat.id,
        user_id=message.from_user.id,
        topic=topic,
        level=level,
        tasks=tasks,
    )
    _drill_sessions[key] = session
    await state.set_state(Drill.waiting_answer)
    await message.answer(format_task_text(session), reply_markup=drill_keyboard())


async def _drill_next(bot, chat_id: int, user_id: int, state: FSMContext) -> None:
    key = (chat_id, user_id)
    session = _drill_sessions.get(key)
    if not session:
        await state.clear()
        return
    session.index += 1
    if session.is_finished:
        _drill_sessions.pop(key, None)
        await state.clear()
        await bot.send_message(chat_id, format_summary(session))
        return
    await bot.send_message(
        chat_id, format_task_text(session), reply_markup=drill_keyboard()
    )


@router.callback_query(F.data == "drill:hint")
async def drill_hint(callback: CallbackQuery) -> None:
    if not callback.from_user or callback.message is None:
        await callback.answer()
        return
    key = (callback.message.chat.id, callback.from_user.id)
    session = _drill_sessions.get(key)
    if not session or session.current_task is None:
        await callback.answer("Сессия не найдена.", show_alert=True)
        return
    hint = session.current_task.hint or "Подсказки нет, попробуй сам."
    await callback.bot.send_message(
        callback.message.chat.id,
        f"💡 Подсказка: {hint}",
        reply_to_message_id=callback.message.message_id,
    )
    await callback.answer()


@router.callback_query(F.data == "drill:skip")
async def drill_skip(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.from_user or callback.message is None:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    key = (chat_id, callback.from_user.id)
    session = _drill_sessions.get(key)
    if not session or session.current_task is None:
        await callback.answer("Сессия не найдена.", show_alert=True)
        return
    task = session.current_task
    session.skipped += 1
    await callback.answer("Пропущено")
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    text = f"⏭ Пропущено. Правильный ответ: {task.answer}"
    if task.solution:
        text += f"\nРешение: {task.solution}"
    await callback.bot.send_message(chat_id, text)
    await _drill_next(callback.bot, chat_id, callback.from_user.id, state)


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


@router.callback_query(F.data.startswith("quiz:"))
async def answer_quiz(callback: CallbackQuery) -> None:
    if not callback.from_user:
        await callback.answer()
        return
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Некорректная кнопка.", show_alert=True)
        return
    try:
        quiz_id = int(parts[1])
        option_index = int(parts[2])
    except ValueError:
        await callback.answer("Некорректная кнопка.", show_alert=True)
        return
    name = callback.from_user.username or callback.from_user.full_name or "—"
    result = await quiz_storage.vote(quiz_id, callback.from_user.id, option_index, name)
    if result is None:
        await callback.answer("Квиз не найден или уже недоступен.", show_alert=True)
        return
    quiz, first_vote, correct = result
    if not first_vote:
        await callback.answer("Ты уже ответил на этот вопрос.")
        return
    correct_letter = OPTION_LETTERS[quiz.correct_index]
    explanation = quiz.explanation[:120]
    if correct:
        text = "Верно! ✅" + (f" {explanation}" if explanation else "")
    else:
        text = (
            f"Неверно ❌ Правильный ответ: {correct_letter}) "
            f"{quiz.options[quiz.correct_index][:80]}"
        )
        if explanation:
            text += f" — {explanation}"
    await callback.answer(text[:200])
    if callback.message is not None:
        try:
            await callback.message.edit_text(
                format_quiz_text(quiz), reply_markup=quiz_keyboard(quiz)
            )
        except Exception:
            pass


@router.message(NewDeadline.name)
async def new_deadline_name(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        await state.clear()
        return
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 200:
        await message.answer(
            "Название должно быть от 2 до 200 символов. Попробуй ещё раз."
        )
        return
    await state.update_data(name=name)
    await state.set_state(NewDeadline.topic)
    await message.answer(
        "Какая тема сейчас в работе? (например: интегралы, ряды, пределы)\n"
        "По ней бот будет присылать ежедневный квиз.",
        reply_markup=cancel_keyboard(),
    )


@router.message(NewDeadline.topic)
async def new_deadline_topic(message: Message, state: FSMContext) -> None:
    if not _is_private(message):
        return
    if await _deny_if_not_admin(message):
        await state.clear()
        return
    topic = (message.text or "").strip()
    if len(topic) < 2 or len(topic) > 100:
        await message.answer("Тема должна быть от 2 до 100 символов. Попробуй ещё раз.")
        return
    await state.update_data(topic=topic)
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
        await message.answer(
            "Не понял дату и время. Формат: ДД.ММ.ГГГГ ЧЧ:ММ (например 20.12.2026 23:59)"
        )
        return
    if expires_at <= now_local():
        await message.answer("Это время уже в прошлом. Введи будущие дату и время.")
        return

    data = await state.get_data()
    name = data.get("name")
    topic = data.get("topic", "")
    if not name or not topic:
        await state.clear()
        await message.answer(
            "Данные потерялись, начни заново: /new", reply_markup=ReplyKeyboardRemove()
        )
        return

    await state.clear()
    await message.answer("Придумываю наказание…", reply_markup=ReplyKeyboardRemove())
    punishment = await generate_punishment(name, expires_at)
    deadline = await storage.add(
        name=name, expires_at=expires_at, punishment=punishment, topic=topic
    )
    if settings.group_chat_id:
        try:
            await message.bot.send_message(
                settings.group_chat_id,
                deadline_announcement_text(deadline),
            )
        except Exception:
            logger.exception(
                "Failed to announce new deadline %s in group chat", deadline.id
            )
    else:
        logger.warning(
            "GROUP_CHAT_ID не задан — уведомление о новом дедлайне не отправлено"
        )
    await message.answer(deadline_created_text(deadline))


@router.message(Drill.waiting_answer)
async def drill_answer(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    key = (message.chat.id, message.from_user.id)
    session = _drill_sessions.get(key)
    if not session or session.current_task is None:
        _drill_sessions.pop(key, None)
        await state.clear()
        return
    answer_text = (message.text or "").strip()
    if not answer_text:
        await message.answer("Пришли ответ текстом.")
        return
    if answer_text.startswith("/"):
        await message.answer(
            "Сейчас идёт тренировка. Ответь на задачу или заверши её командой /cancel."
        )
        return
    task = session.current_task
    await _typing(message)
    correct, comment = await check_drill_answer(task, answer_text)
    if correct:
        session.correct += 1
        result_text = f"✅ Верно! Ответ: {task.answer}"
    else:
        result_text = f"❌ Неверно. Правильный ответ: {task.answer}"
    if comment:
        result_text += f"\n{comment}"
    if task.solution:
        result_text += f"\n\nРешение: {task.solution}"
    await message.answer(result_text)
    await _drill_next(message.bot, message.chat.id, message.from_user.id, state)
