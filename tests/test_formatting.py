from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from mathflow.formatting import count_ru, format_remaining, parse_deadline, plural_ru

TZ = ZoneInfo("Europe/Moscow")


def test_parse_deadline():
    assert parse_deadline("20.12.2026 23:59", TZ) == datetime(2026, 12, 20, 23, 59, tzinfo=TZ)
    assert parse_deadline("20.12.26 09:05", TZ) == datetime(2026, 12, 20, 9, 5, tzinfo=TZ)
    assert parse_deadline("2026-12-20 09:05", TZ) == datetime(2026, 12, 20, 9, 5, tzinfo=TZ)
    with pytest.raises(ValueError):
        parse_deadline("20.12.2026", TZ)


def test_plural_and_count():
    cases = {1: "задача", 2: "задачи", 5: "задач", 11: "задач", 21: "задача"}
    for n, expected in cases.items():
        assert plural_ru(n, "задача", "задачи", "задач") == expected
    assert count_ru(14, "задача", "задачи", "задач") == "14 задач"


def test_format_remaining():
    assert format_remaining(timedelta(seconds=-5)) == "срок истёк"
    assert format_remaining(timedelta(seconds=30)) == "меньше минуты"
    assert format_remaining(timedelta(days=2, hours=3, minutes=50)) == "2 дня 3 часа"
    assert format_remaining(timedelta(hours=1, minutes=5)) == "1 час 5 минут"
    assert format_remaining(timedelta(minutes=1)) == "1 минута"
