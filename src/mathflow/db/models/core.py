from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mathflow.db.base import Base


class ProblemStatus(str, enum.Enum):
    SOLVED_SELF = "solved_self"
    SOLVED_WITH_HELP = "solved_with_help"
    ERROR = "error"
    SKIPPED = "skipped"


class TrackerStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    DONE = "done"


class AssignmentStatus(str, enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    MISSED = "missed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tz: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    streak_current: Mapped[int] = mapped_column(Integer, default=0)
    streak_best: Mapped[int] = mapped_column(Integer, default=0)
    last_streak_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_active_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    trackers: Mapped[list[Tracker]] = relationship(back_populates="user")


class Textbook(Base):
    __tablename__ = "textbooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(500))
    total_problems: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    topics: Mapped[list[Topic]] = relationship(back_populates="textbook", cascade="all, delete-orphan")
    trackers: Mapped[list[Tracker]] = relationship(back_populates="textbook")


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(500))
    order: Mapped[int] = mapped_column(Integer, default=0)
    problem_start: Mapped[int] = mapped_column(Integer)
    problem_end: Mapped[int] = mapped_column(Integer)

    textbook: Mapped[Textbook] = relationship(back_populates="topics")


class Tracker(Base):
    __tablename__ = "trackers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    deadline_date: Mapped[date] = mapped_column(Date)
    study_days: Mapped[str] = mapped_column(String(64), default="mon,tue,wed,thu,fri")  # csv of weekday codes
    daily_quota: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[TrackerStatus] = mapped_column(Enum(TrackerStatus), default=TrackerStatus.ACTIVE)
    start_date: Mapped[date] = mapped_column(Date)
    problem_start: Mapped[int] = mapped_column(Integer, default=1)
    problem_end: Mapped[int] = mapped_column(Integer, default=1)
    next_problem_cursor: Mapped[int] = mapped_column(Integer, default=1)
    total_problems: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="trackers")
    textbook: Mapped[Textbook] = relationship(back_populates="trackers")
    assignments: Mapped[list[DailyAssignment]] = relationship(back_populates="tracker", cascade="all, delete-orphan")
    logs: Mapped[list[ProblemLog]] = relationship(back_populates="tracker", cascade="all, delete-orphan")


class DailyAssignment(Base):
    __tablename__ = "daily_assignments"
    __table_args__ = (UniqueConstraint("tracker_id", "date", name="uq_assignment_tracker_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tracker_id: Mapped[int] = mapped_column(ForeignKey("trackers.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    problem_from: Mapped[int] = mapped_column(Integer)
    problem_to: Mapped[int] = mapped_column(Integer)
    planned_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[AssignmentStatus] = mapped_column(Enum(AssignmentStatus), default=AssignmentStatus.PENDING)
    completed_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tracker: Mapped[Tracker] = relationship(back_populates="assignments")


class ProblemLog(Base):
    __tablename__ = "problem_logs"
    __table_args__ = (UniqueConstraint("tracker_id", "problem_number", name="uq_log_tracker_problem"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    tracker_id: Mapped[int] = mapped_column(ForeignKey("trackers.id", ondelete="CASCADE"))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    problem_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[ProblemStatus] = mapped_column(Enum(ProblemStatus))
    error_topic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    solved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    review_due_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tracker: Mapped[Tracker] = relationship(back_populates="logs")
