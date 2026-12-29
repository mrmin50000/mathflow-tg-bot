from __future__ import annotations

from datetime import datetime

from mathflow.formatting import format_dt, format_remaining, now_local
from mathflow.storage import Deadline


def _topic_line(deadline: Deadline) -> str:
    return f"Тема: {deadline.topic}\n" if deadline.topic else ""


def deadline_created_text(deadline: Deadline, now: datetime | None = None) -> str:
    now = now or now_local()
    return (
        "✅ Дедлайн создан\n\n"
        f"Название: {deadline.name}\n"
        f"{_topic_line(deadline)}"
        f"Срок: {format_dt(deadline.expires_at)}\n"
        f"Осталось: {format_remaining(deadline.expires_at - now)}\n"
        f"Наказание: {deadline.punishment}"
    )


def deadline_announcement_text(deadline: Deadline, now: datetime | None = None) -> str:
    now = now or now_local()
    return (
        "🆕 Новый дедлайн!\n\n"
        f"Название: {deadline.name}\n"
        f"{_topic_line(deadline)}"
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
                *([f"  Тема: {deadline.topic}"] if deadline.topic else []),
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
                *([f"  Тема: {deadline.topic}"] if deadline.topic else []),
                f"  Срок: {format_dt(deadline.expires_at)}",
                f"  Осталось: {format_remaining(deadline.expires_at - now)}",
                f"  Наказание: {deadline.punishment}",
                "",
            ]
        )
    return "\n".join(lines).rstrip()


def deadline_expired_text(deadline: Deadline) -> str:
    topic = f"Тема: {deadline.topic}\n" if deadline.topic else ""
    return (
        f"⌛ Дедлайн «{deadline.name}» кончился!\n"
        f"{topic}"
        f"Срок был: {format_dt(deadline.expires_at)}\n"
        f"Наказание: {deadline.punishment}"
    )
