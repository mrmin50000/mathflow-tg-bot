from __future__ import annotations

from datetime import datetime

from mathflow.formatting import format_dt, format_remaining, now_local
from mathflow.storage import Deadline


def deadline_created_text(deadline: Deadline, now: datetime | None = None) -> str:
    now = now or now_local()
    return (
        "✅ Дедлайн создан\n\n"
        f"Название: {deadline.name}\n"
        f"Срок: {format_dt(deadline.expires_at)}\n"
        f"Осталось: {format_remaining(deadline.expires_at - now)}\n"
        f"Наказание: {deadline.punishment}"
    )


def deadline_announcement_text(deadline: Deadline, now: datetime | None = None) -> str:
    now = now or now_local()
    return (
        "🆕 Новый дедлайн!\n\n"
        f"Название: {deadline.name}\n"
        f"Срок: {format_dt(deadline.expires_at)}\n"
        f"Осталось: {format_remaining(deadline.expires_at - now)}\n"
        f"Наказание: {deadline.punishment}"
    )


def deadline_list_text(deadlines: list[Deadline], now: datetime) -> str:
    lines = ["Активные дедлайны:", ""]
    for deadline in deadlines:
        remaining = deadline.expires_at - now
        if remaining.total_seconds() <= 0:
            remaining_text = "срок истёк"
        else:
            remaining_text = format_remaining(remaining)
        lines.extend(
            [
                f"#{deadline.id} {deadline.name}",
                f"  Срок: {format_dt(deadline.expires_at)}",
                f"  Осталось: {remaining_text}",
                f"  Наказание: {deadline.punishment}",
                "",
            ]
        )
    return "\n".join(lines).rstrip()


def daily_reminder_text(deadlines: list[Deadline], now: datetime | None = None) -> str:
    now = now or now_local()
    lines = ["⏰ Напоминание о дедлайнах", ""]
    for deadline in deadlines:
        lines.extend(
            [
                f"• {deadline.name}",
                f"  Срок: {format_dt(deadline.expires_at)}",
                f"  Осталось: {format_remaining(deadline.expires_at - now)}",
                f"  Наказание: {deadline.punishment}",
                "",
            ]
        )
    return "\n".join(lines).rstrip()


def deadline_expired_text(deadline: Deadline) -> str:
    return (
        f"⌛ Дедлайн «{deadline.name}» кончился!\n"
        f"Срок был: {format_dt(deadline.expires_at)}\n"
        f"Наказание: {deadline.punishment}"
    )
