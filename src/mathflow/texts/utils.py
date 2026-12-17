from __future__ import annotations

from datetime import date
from html import escape


def h(text: str | None) -> str:
    return escape(text or "")


MONTHS_GENITIVE = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}

WEEKDAYS_FULL = {
    0: "Понедельник",
    1: "Вторник",
    2: "Среда",
    3: "Четверг",
    4: "Пятница",
    5: "Суббота",
    6: "Воскресенье",
}


def plural_ru(n: int, one: str, few: str, many: str) -> str:
    """Return the correct Russian plural form for the number n."""
    n = abs(n) % 100
    if 11 <= n <= 19:
        return many
    n %= 10
    if n == 1:
        return one
    if 2 <= n <= 4:
        return few
    return many


def count_ru(n: int, one: str, few: str, many: str) -> str:
    return f"{n} {plural_ru(n, one, few, many)}"


def format_date_ru(d: date) -> str:
    return f"{d.day} {MONTHS_GENITIVE[d.month]}"


def format_weekday_date_ru(d: date) -> str:
    return f"{WEEKDAYS_FULL[d.weekday()]}, {format_date_ru(d)}"


def days_left_text(days: int) -> str:
    if days > 0:
        return f"До дедлайна {count_ru(days, 'день', 'дня', 'дней')}"
    if days == 0:
        return "Дедлайн сегодня"
    return f"Дедлайн прошёл {count_ru(-days, 'день', 'дня', 'дней')} назад"
