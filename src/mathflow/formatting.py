from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from mathflow.config import settings

APP_TZ = ZoneInfo(settings.tz)


def now_local() -> datetime:
    return datetime.now(APP_TZ)


def format_dt(dt: datetime, tz: ZoneInfo | None = None) -> str:
    return dt.astimezone(tz or APP_TZ).strftime("%d.%m.%Y %H:%M")


def parse_deadline(text: str, tz: ZoneInfo | None = None) -> datetime:
    """Parse 'ДД.ММ.ГГГГ ЧЧ:ММ' (and a couple of close variants) into an aware datetime."""
    cleaned = " ".join((text or "").strip().split())
    tz = tz or APP_TZ
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
        return parsed.replace(tzinfo=tz)
    raise ValueError("bad deadline")


def plural_ru(n: int, one: str, few: str, many: str) -> str:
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


def format_remaining(delta: timedelta) -> str:
    total_seconds = int(delta.total_seconds())
    if total_seconds <= 0:
        return "срок истёк"
    if total_seconds < 60:
        return "меньше минуты"

    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60

    parts: list[str] = []
    if days:
        parts.append(count_ru(days, "день", "дня", "дней"))
    if hours:
        parts.append(count_ru(hours, "час", "часа", "часов"))
    if minutes and days == 0:
        parts.append(count_ru(minutes, "минута", "минуты", "минут"))
    if not parts:
        parts.append("меньше минуты")
    return " ".join(parts)
