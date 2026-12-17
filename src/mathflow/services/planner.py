from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

WEEKDAY_CODES = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}
CODE_BY_WEEKDAY = {v: k for k, v in WEEKDAY_CODES.items()}

WEEKDAY_RU = {
    0: "Пн",
    1: "Вт",
    2: "Ср",
    3: "Чт",
    4: "Пт",
    5: "Сб",
    6: "Вс",
}

WEEKDAY_RU_FULL = {
    0: "Понедельник",
    1: "Вторник",
    2: "Среда",
    3: "Четверг",
    4: "Пятница",
    5: "Суббота",
    6: "Воскресенье",
}


def parse_study_days(value: str) -> set[int]:
    days: set[int] = set()
    for part in value.split(","):
        part = part.strip().lower()
        if not part:
            continue
        if part not in WEEKDAY_CODES:
            raise ValueError(f"Unknown weekday code: {part}")
        days.add(WEEKDAY_CODES[part])
    if not days:
        raise ValueError("No study days selected")
    return days


def format_study_days(value: str) -> str:
    days = sorted(parse_study_days(value))
    return ", ".join(WEEKDAY_RU[d] for d in days)


def is_study_day(d: date, study_days: str) -> bool:
    return d.weekday() in parse_study_days(study_days)


def count_study_days(start: date, end: date, study_days: str) -> int:
    """Count study days from start to end inclusive."""
    if end < start:
        return 0
    allowed = parse_study_days(study_days)
    count = 0
    cur = start
    while cur <= end:
        if cur.weekday() in allowed:
            count += 1
        cur += timedelta(days=1)
    return count


def has_study_day_between(start_exclusive: date, end_exclusive: date, study_days: str) -> bool:
    """True if there is at least one study day strictly between the two dates."""
    allowed = parse_study_days(study_days)
    cur = start_exclusive + timedelta(days=1)
    while cur < end_exclusive:
        if cur.weekday() in allowed:
            return True
        cur += timedelta(days=1)
    return False


def next_weekend_due(d: date) -> date:
    """Date when a skipped problem should resurface: the upcoming weekend."""
    weekday = d.weekday()
    if weekday < 5:
        return d + timedelta(days=5 - weekday)  # ближайшая суббота
    if weekday == 5:
        return d + timedelta(days=1)  # суббота -> воскресенье
    return d + timedelta(days=6)  # воскресенье -> следующая суббота


def remaining_study_days(from_date: date, deadline: date, study_days: str, include_today: bool = True) -> int:
    start = from_date if include_today else from_date + timedelta(days=1)
    return count_study_days(start, deadline, study_days)


def calculate_daily_quota(total_remaining: int, workdays_left: int) -> int:
    if total_remaining <= 0:
        return 0
    if workdays_left <= 0:
        return total_remaining  # дедлайн прошёл/сегодня не учебный - нужно всё закрыть
    return max(1, ceil(total_remaining / workdays_left))


@dataclass
class AssignmentPlan:
    problem_from: int
    problem_to: int
    count: int


def plan_for_today(
    *,
    next_problem: int,
    total_end: int,
    deadline: date,
    study_days: str,
    today: date,
) -> AssignmentPlan | None:
    remaining = total_end - next_problem + 1
    if remaining <= 0:
        return None

    # If today is not a study day, still allow planning (user may want to work), but quota uses remaining study days.
    include_today = is_study_day(today, study_days)
    days_left = remaining_study_days(today, deadline, study_days, include_today=include_today)
    quota = calculate_daily_quota(remaining, days_left)
    quota = min(quota, remaining)
    problem_from = next_problem
    problem_to = next_problem + quota - 1
    return AssignmentPlan(problem_from=problem_from, problem_to=problem_to, count=quota)


def estimate_minutes(problem_count: int, minutes_per_problem: int = 3) -> int:
    # грубая оценка для математики: ~3 мин на задачу
    return max(5, problem_count * minutes_per_problem)
