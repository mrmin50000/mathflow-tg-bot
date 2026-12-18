from aiogram.fsm.state import State, StatesGroup


class NewDeadline(StatesGroup):
    name = State()
    expires_at = State()
