from datetime import date

import pytest

from mathflow.services.planner import (
    calculate_daily_quota,
    has_study_day_between,
    is_study_day,
    next_weekend_due,
    plan_for_today,
    remaining_study_days,
)


def test_daily_quota_rounds_up_and_minimum_one():
    assert calculate_daily_quota(0, 10) == 0
    assert calculate_daily_quota(10, 3) == 4
    assert calculate_daily_quota(1, 5) == 1
    assert calculate_daily_quota(5, 0) == 5


def test_remaining_study_days_weekdays_only():
    # 2026-12-14 is Monday, 2026-12-20 is Sunday
    monday = date(2026, 12, 14)
    sunday = date(2026, 12, 20)
    assert remaining_study_days(monday, sunday, "mon,tue,wed,thu,fri") == 5
    assert remaining_study_days(monday, sunday, "mon,tue,wed,thu,fri", include_today=False) == 4
    assert remaining_study_days(sunday, sunday, "mon,tue,wed,thu,fri") == 0


def test_plan_for_today_spreads_remaining_problems():
    monday = date(2026, 12, 14)
    friday = date(2026, 12, 18)
    plan = plan_for_today(
        next_problem=1,
        total_end=50,
        deadline=friday,
        study_days="mon,tue,wed,thu,fri",
        today=monday,
    )
    assert plan is not None
    assert plan.count == 10
    assert (plan.problem_from, plan.problem_to) == (1, 10)


def test_plan_for_today_returns_none_when_exhausted():
    plan = plan_for_today(
        next_problem=11,
        total_end=10,
        deadline=date(2026, 12, 31),
        study_days="mon,tue,wed,thu,fri",
        today=date(2026, 12, 14),
    )
    assert plan is None


def test_skip_resurfaces_on_upcoming_weekend():
    # Wednesday -> Saturday
    assert next_weekend_due(date(2026, 12, 16)) == date(2026, 12, 19)
    # Saturday -> Sunday
    assert next_weekend_due(date(2026, 12, 19)) == date(2026, 12, 20)
    # Sunday -> next Saturday
    assert next_weekend_due(date(2026, 12, 20)) == date(2026, 12, 26)


def test_has_study_day_between_respects_study_days():
    friday = date(2026, 12, 18)
    monday = date(2026, 12, 21)
    # weekend between Fri and Mon: no study day for Mon-Fri schedule
    assert not has_study_day_between(friday, monday, "mon,tue,wed,thu,fri")
    # but with everyday schedule Saturday is a study day
    assert has_study_day_between(friday, monday, "mon,tue,wed,thu,fri,sat,sun")
    # missed Tuesday (Mon -> Thu) breaks Mon-Fri streak
    assert has_study_day_between(date(2026, 12, 14), date(2026, 12, 17), "mon,tue,wed,thu,fri")
    # adjacent study days have nothing between
    assert not has_study_day_between(monday, date(2026, 12, 22), "mon,tue,wed,thu,fri")


def test_is_study_day():
    assert is_study_day(date(2026, 12, 16), "mon,tue,wed,thu,fri")  # Wednesday
    assert not is_study_day(date(2026, 12, 19), "mon,tue,wed,thu,fri")  # Saturday
    with pytest.raises(ValueError):
        is_study_day(date(2026, 12, 16), "")
