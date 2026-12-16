from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from mathflow.db.models import (
    AssignmentStatus,
    DailyAssignment,
    ProblemLog,
    ProblemStatus,
    Textbook,
    Topic,
    Tracker,
    TrackerStatus,
    User,
)
from mathflow.config import settings
from mathflow.services.planner import calculate_daily_quota, is_study_day, plan_for_today, remaining_study_days


APP_TZ = ZoneInfo(settings.tz)


def today_moscow() -> date:
    return datetime.now(APP_TZ).date()


async def get_or_create_user(session: AsyncSession, tg_id: int, username: str | None) -> User:
    user = await session.get(User, tg_id)
    if user is None:
        user = User(id=tg_id, username=username, tz="Europe/Moscow")
        session.add(user)
        await session.flush()
    else:
        if username and user.username != username:
            user.username = username
    return user


async def get_active_tracker(session: AsyncSession, user_id: int) -> Tracker | None:
    stmt = (
        select(Tracker)
        .options(selectinload(Tracker.textbook).selectinload(Textbook.topics))
        .where(Tracker.user_id == user_id, Tracker.status == TrackerStatus.ACTIVE)
        .order_by(Tracker.created_at.desc())
        .limit(1)
    )
    res = await session.execute(stmt)
    return res.scalar_one_or_none()


async def create_tracker(
    session: AsyncSession,
    *,
    user_id: int,
    title: str,
    problem_start: int,
    problem_end: int,
    deadline: date,
    study_days: str,
) -> Tracker:
    # Deactivate previous active trackers for MVP simplicity
    existing = await session.execute(
        select(Tracker).where(Tracker.user_id == user_id, Tracker.status == TrackerStatus.ACTIVE)
    )
    for tr in existing.scalars().all():
        tr.status = TrackerStatus.PAUSED

    total = problem_end - problem_start + 1
    textbook = Textbook(owner_user_id=user_id, title=title, total_problems=total)
    session.add(textbook)
    await session.flush()

    topic = Topic(
        textbook_id=textbook.id,
        title="Общий курс",
        order=1,
        problem_start=problem_start,
        problem_end=problem_end,
    )
    session.add(topic)

    today = today_moscow()
    days_left = remaining_study_days(today, deadline, study_days, include_today=is_study_day(today, study_days))
    quota = calculate_daily_quota(total, days_left)

    tracker = Tracker(
        user_id=user_id,
        textbook_id=textbook.id,
        deadline_date=deadline,
        study_days=study_days,
        daily_quota=quota,
        status=TrackerStatus.ACTIVE,
        start_date=today,
        problem_start=problem_start,
        problem_end=problem_end,
        next_problem_cursor=problem_start,
        total_problems=total,
    )
    session.add(tracker)
    await session.flush()
    await session.refresh(tracker)
    return tracker


async def get_or_create_today_assignment(session: AsyncSession, tracker: Tracker, today: date | None = None) -> DailyAssignment | None:
    today = today or today_moscow()
    stmt = select(DailyAssignment).where(DailyAssignment.tracker_id == tracker.id, DailyAssignment.date == today)
    res = await session.execute(stmt)
    assignment = res.scalar_one_or_none()
    if assignment:
        return assignment

    plan = plan_for_today(
        next_problem=tracker.next_problem_cursor,
        total_end=tracker.problem_end,
        deadline=tracker.deadline_date,
        study_days=tracker.study_days,
        today=today,
    )
    if plan is None:
        tracker.status = TrackerStatus.DONE
        return None

    # keep tracker's daily_quota in sync
    tracker.daily_quota = plan.count

    assignment = DailyAssignment(
        tracker_id=tracker.id,
        date=today,
        problem_from=plan.problem_from,
        problem_to=plan.problem_to,
        planned_count=plan.count,
        status=AssignmentStatus.PENDING,
        completed_count=0,
    )
    session.add(assignment)
    await session.flush()
    return assignment


async def get_problem_log(session: AsyncSession, tracker_id: int, problem_number: int) -> ProblemLog | None:
    stmt = select(ProblemLog).where(ProblemLog.tracker_id == tracker_id, ProblemLog.problem_number == problem_number)
    res = await session.execute(stmt)
    return res.scalar_one_or_none()


async def upsert_problem_log(
    session: AsyncSession,
    *,
    user_id: int,
    tracker: Tracker,
    problem_number: int,
    status: ProblemStatus,
    error_topic: str | None = None,
) -> ProblemLog:
    log = await get_problem_log(session, tracker.id, problem_number)
    now = datetime.now(timezone.utc)
    review_due_at = None
    if status in (ProblemStatus.ERROR, ProblemStatus.SOLVED_WITH_HELP):
        review_due_at = today_moscow() + timedelta(days=2)

    if log is None:
        log = ProblemLog(
            user_id=user_id,
            tracker_id=tracker.id,
            problem_number=problem_number,
            status=status,
            error_topic=error_topic,
            solved_at=now,
            review_due_at=review_due_at,
        )
        session.add(log)
    else:
        log.status = status
        log.error_topic = error_topic
        log.solved_at = now
        log.review_due_at = review_due_at
        if status == ProblemStatus.SOLVED_SELF:
            log.review_due_at = None
    await session.flush()

    # advance cursor past contiguous done problems
    await _advance_cursor(session, tracker)
    await _refresh_assignment_completion(session, tracker)
    await _update_last_active(session, user_id)
    return log


async def _advance_cursor(session: AsyncSession, tracker: Tracker) -> None:
    # cursor moves to next problem that has no "counted" log
    stmt = select(ProblemLog.problem_number, ProblemLog.status).where(ProblemLog.tracker_id == tracker.id)
    res = await session.execute(stmt)
    done = {num for num, st in res.all() if st != ProblemStatus.SKIPPED}
    cursor = tracker.next_problem_cursor
    while cursor <= tracker.problem_end and cursor in done:
        cursor += 1
    tracker.next_problem_cursor = cursor
    if cursor > tracker.problem_end:
        tracker.status = TrackerStatus.DONE


async def _refresh_assignment_completion(session: AsyncSession, tracker: Tracker) -> None:
    today = today_moscow()
    stmt = select(DailyAssignment).where(DailyAssignment.tracker_id == tracker.id, DailyAssignment.date == today)
    res = await session.execute(stmt)
    assignment = res.scalar_one_or_none()
    if not assignment:
        return
    # count logs for problems in today's range that are not skipped
    stmt2 = select(func.count()).select_from(ProblemLog).where(
        ProblemLog.tracker_id == tracker.id,
        ProblemLog.problem_number >= assignment.problem_from,
        ProblemLog.problem_number <= assignment.problem_to,
        ProblemLog.status != ProblemStatus.SKIPPED,
    )
    res2 = await session.execute(stmt2)
    assignment.completed_count = int(res2.scalar_one() or 0)
    if assignment.completed_count >= assignment.planned_count:
        assignment.status = AssignmentStatus.DONE
    elif assignment.completed_count > 0:
        assignment.status = AssignmentStatus.IN_PROGRESS


async def _update_last_active(session: AsyncSession, user_id: int) -> None:
    user = await session.get(User, user_id)
    if user:
        user.last_active_date = today_moscow()


async def update_streak_for_today(session: AsyncSession, user: User, assignment: DailyAssignment) -> None:
    """Count streak if today's assignment is completed (quota closed) with non-skip statuses."""
    today = today_moscow()
    if assignment.status != AssignmentStatus.DONE:
        return
    if user.last_streak_date == today:
        return
    yesterday = today - timedelta(days=1)
    if user.last_streak_date == yesterday:
        user.streak_current += 1
    else:
        # If yesterday was not a study day gap logic could be added; MVP: reset
        # but keep streak if last_streak_date was recent study day? keep simple: consecutive calendar days of completion
        user.streak_current = 1
    user.streak_best = max(user.streak_best, user.streak_current)
    user.last_streak_date = today


@dataclass
class TrackerStats:
    title: str
    total: int
    done: int
    errors: int
    helped: int
    skipped: int
    remaining: int
    streak: int
    best_streak: int
    deadline: date
    daily_quota: int


async def get_stats(session: AsyncSession, user_id: int) -> TrackerStats | None:
    tracker = await get_active_tracker(session, user_id)
    if not tracker:
        return None
    stmt = select(ProblemLog.status, func.count()).where(ProblemLog.tracker_id == tracker.id).group_by(ProblemLog.status)
    res = await session.execute(stmt)
    counts = {status: cnt for status, cnt in res.all()}
    done = int(counts.get(ProblemStatus.SOLVED_SELF, 0)) + int(counts.get(ProblemStatus.SOLVED_WITH_HELP, 0))
    errors = int(counts.get(ProblemStatus.ERROR, 0))
    helped = int(counts.get(ProblemStatus.SOLVED_WITH_HELP, 0))
    skipped = int(counts.get(ProblemStatus.SKIPPED, 0))
    # "done" for progress includes any logged as done? solved_self/helped count as progress; errors also attempted but not done.
    # We'll count solved_self + solved_with_help as completed.
    user = await session.get(User, user_id)
    return TrackerStats(
        title=tracker.textbook.title,
        total=tracker.total_problems,
        done=done,
        errors=errors,
        helped=helped,
        skipped=skipped,
        remaining=max(0, tracker.total_problems - done),
        streak=user.streak_current if user else 0,
        best_streak=user.streak_best if user else 0,
        deadline=tracker.deadline_date,
        daily_quota=tracker.daily_quota,
    )


async def get_error_topics(session: AsyncSession, tracker_id: int, limit: int = 10) -> list[tuple[str, int]]:
    stmt = (
        select(ProblemLog.error_topic, func.count().label("cnt"))
        .where(
            ProblemLog.tracker_id == tracker_id,
            ProblemLog.status.in_([ProblemStatus.ERROR, ProblemStatus.SOLVED_WITH_HELP]),
            ProblemLog.error_topic.is_not(None),
            ProblemLog.error_topic != "",
        )
        .group_by(ProblemLog.error_topic)
        .order_by(func.count().desc())
        .limit(limit)
    )
    res = await session.execute(stmt)
    return [(row[0], int(row[1])) for row in res.all()]


async def get_due_reviews(session: AsyncSession, tracker_id: int, today: date | None = None, limit: int = 10) -> list[ProblemLog]:
    today = today or today_moscow()
    stmt = (
        select(ProblemLog)
        .where(
            ProblemLog.tracker_id == tracker_id,
            ProblemLog.status.in_([ProblemStatus.ERROR, ProblemStatus.SOLVED_WITH_HELP]),
            ProblemLog.review_due_at.is_not(None),
            ProblemLog.review_due_at <= today,
        )
        .order_by(ProblemLog.review_due_at.asc(), ProblemLog.solved_at.asc())
        .limit(limit)
    )
    res = await session.execute(stmt)
    return list(res.scalars().all())


async def reschedule_tracker(
    session: AsyncSession,
    tracker: Tracker,
    *,
    new_deadline: date | None = None,
    new_study_days: str | None = None,
) -> Tracker:
    if new_deadline:
        tracker.deadline_date = new_deadline
    if new_study_days:
        tracker.study_days = new_study_days
    today = today_moscow()
    remaining = tracker.problem_end - tracker.next_problem_cursor + 1
    days_left = remaining_study_days(
        today,
        tracker.deadline_date,
        tracker.study_days,
        include_today=is_study_day(today, tracker.study_days),
    )
    tracker.daily_quota = calculate_daily_quota(max(0, remaining), days_left)

    # Invalidate today's assignment if not completed so it can be regenerated with new quota.
    stmt = select(DailyAssignment).where(DailyAssignment.tracker_id == tracker.id, DailyAssignment.date == today)
    res = await session.execute(stmt)
    assignment = res.scalar_one_or_none()
    if assignment and assignment.status != AssignmentStatus.DONE:
        await session.delete(assignment)
        await session.flush()
    return tracker


async def get_day_logs(session: AsyncSession, tracker_id: int, problem_from: int, problem_to: int) -> dict[int, ProblemLog]:
    stmt = select(ProblemLog).where(
        ProblemLog.tracker_id == tracker_id,
        ProblemLog.problem_number >= problem_from,
        ProblemLog.problem_number <= problem_to,
    )
    res = await session.execute(stmt)
    return {log.problem_number: log for log in res.scalars().all()}
