from datetime import date

from mathflow.texts.utils import (
    count_ru,
    days_left_text,
    format_date_ru,
    format_weekday_date_ru,
    plural_ru,
)


def test_plural_ru():
    cases = {1: "задача", 2: "задачи", 3: "задачи", 4: "задачи", 5: "задач", 11: "задач", 21: "задача", 112: "задач"}
    for n, expected in cases.items():
        assert plural_ru(n, "задача", "задачи", "задач") == expected
    assert count_ru(14, "задача", "задачи", "задач") == "14 задач"


def test_russian_dates():
    d = date(2026, 12, 16)  # Wednesday
    assert format_date_ru(d) == "16 декабря"
    assert format_weekday_date_ru(d) == "Среда, 16 декабря"


def test_days_left_text():
    assert days_left_text(14) == "До дедлайна 14 дней"
    assert days_left_text(2) == "До дедлайна 2 дня"
    assert days_left_text(1) == "До дедлайна 1 день"
    assert days_left_text(0) == "Дедлайн сегодня"
    assert days_left_text(-3) == "Дедлайн прошёл 3 дня назад"
