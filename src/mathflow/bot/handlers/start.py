from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mathflow.bot.keyboards import main_menu
from mathflow.db.session import SessionFactory
from mathflow.services.tracker_service import get_or_create_user

router = Router()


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
