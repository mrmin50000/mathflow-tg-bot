from aiogram.fsm.state import State, StatesGroup


class Onboarding(StatesGroup):
    title = State()
    range = State()
    deadline = State()
    study_days = State()
    confirm = State()


class Report(StatesGroup):
    waiting_topic = State()


class Reschedule(StatesGroup):
    choosing = State()
    new_deadline = State()
    new_study_days = State()
