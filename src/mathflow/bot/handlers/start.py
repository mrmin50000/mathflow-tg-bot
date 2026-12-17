from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mathflow.bot.keyboards import main_menu
from mathflow.db.session import SessionFactory
from mathflow.services.tracker_service import get_or_create_user

router = Router()


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "Что я умею:\n\n"
        "📚 <b>Создать трекер</b> (/new) — учебник, диапазон задач, дедлайн и учебные дни.\n"
        "📅 <b>Сегодня</b> (/today) — план на день и отчёт по задачам.\n"
        "📊 <b>Статистика</b> (/stats) — прогресс, серия и карта пробелов.\n"
        "🔁 <b>Повторение ошибок</b> (/review) — красная зона: ошибки, разборы и пропуски.\n\n"
        "Если отстаёшь от графика — нажми «⚙️ Сдвинуть график» в карточке дня: "
        "можно изменить дедлайн или учебные дни.",
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with SessionFactory() as session:
        async with session.begin():
            await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await message.answer(
        "Привет! Я MathFlow — помогу пройти учебник по математике до дедлайна.\n\n"
        "Что делаем?",
        reply_markup=main_menu(),
    )


@router.message(F.text == "Отмена")
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Ок, отменил.", reply_markup=main_menu())
