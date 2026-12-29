from aiogram.fsm.state import State, StatesGroup


class NewDeadline(StatesGroup):
    name = State()
    topic = State()
    expires_at = State()


class Drill(StatesGroup):
    waiting_answer = State()
