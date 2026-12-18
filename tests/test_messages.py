import asyncio
from datetime import datetime, timedelta, timezone

from mathflow.messages import (
    daily_reminder_text,
    deadline_announcement_text,
    deadline_created_text,
    deadline_expired_text,
    deadline_list_text,
)
from mathflow.storage import Deadline

TZ = timezone(timedelta(hours=3))


def _deadline():
    now = datetime(2026, 12, 18, 10, 0, tzinfo=TZ)
    deadline = Deadline(
        id=1,
        name="Сдать ДЗ",
        expires_at=now + timedelta(days=2, hours=4),
        punishment="Принести печеньки",
        created_at=now,
    )
    return now, deadline


def test_messages_include_punishment():
    now, deadline = _deadline()

    created = deadline_created_text(deadline, now)
    assert "Сдать ДЗ" in created
    assert "Принести печеньки" in created
    assert "2 дня 4 часа" in created

    announcement = deadline_announcement_text(deadline, now)
    assert "Новый дедлайн" in announcement
    assert "Сдать ДЗ" in announcement
    assert "Принести печеньки" in announcement
    assert "2 дня 4 часа" in announcement

    reminder = daily_reminder_text([deadline], now)
    assert "Напоминание" in reminder
    assert "Принести печеньки" in reminder
    assert "2 дня 4 часа" in reminder

    expired = deadline_expired_text(deadline)
    assert "кончился" in expired
    assert "Сдать ДЗ" in expired
    assert "Принести печеньки" in expired

    listing = deadline_list_text([deadline], now)
    assert "Сдать ДЗ" in listing
    assert "Принести печеньки" in listing


def test_punishment_fallback_without_api_key(monkeypatch):
    from mathflow import opencode

    monkeypatch.setattr(opencode.settings, "opencode_api_key", "")
    result = asyncio.run(opencode.generate_punishment("Сдать ДЗ", datetime.now(timezone.utc)))
    assert result == opencode.FALLBACK_PUNISHMENT
