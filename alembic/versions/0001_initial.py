"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

problem_status = sa.Enum(
    "SOLVED_SELF",
    "SOLVED_WITH_HELP",
    "ERROR",
    "SKIPPED",
    name="problemstatus",
)
tracker_status = sa.Enum("ACTIVE", "PAUSED", "DONE", name="trackerstatus")
assignment_status = sa.Enum("PENDING", "IN_PROGRESS", "DONE", "MISSED", name="assignmentstatus")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("tz", sa.String(length=64), nullable=False),
        sa.Column("streak_current", sa.Integer(), nullable=False),
        sa.Column("streak_best", sa.Integer(), nullable=False),
        sa.Column("last_streak_date", sa.Date(), nullable=True),
        sa.Column("last_active_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_table(
        "textbooks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("owner_user_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("total_problems", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"]),
    )
    op.create_table(
        "topics",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.Column("problem_start", sa.Integer(), nullable=False),
        sa.Column("problem_end", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["textbook_id"], ["textbooks.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "trackers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("textbook_id", sa.Integer(), nullable=False),
        sa.Column("deadline_date", sa.Date(), nullable=False),
        sa.Column("study_days", sa.String(length=64), nullable=False),
        sa.Column("daily_quota", sa.Integer(), nullable=False),
        sa.Column("status", tracker_status, nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("problem_start", sa.Integer(), nullable=False),
        sa.Column("problem_end", sa.Integer(), nullable=False),
        sa.Column("next_problem_cursor", sa.Integer(), nullable=False),
        sa.Column("total_problems", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["textbook_id"], ["textbooks.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "daily_assignments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tracker_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("problem_from", sa.Integer(), nullable=False),
        sa.Column("problem_to", sa.Integer(), nullable=False),
        sa.Column("planned_count", sa.Integer(), nullable=False),
        sa.Column("status", assignment_status, nullable=False),
        sa.Column("completed_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["tracker_id"], ["trackers.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("tracker_id", "date", name="uq_assignment_tracker_date"),
    )
    op.create_table(
        "problem_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("tracker_id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=True),
        sa.Column("problem_number", sa.Integer(), nullable=False),
        sa.Column("status", problem_status, nullable=False),
        sa.Column("error_topic", sa.String(length=255), nullable=True),
        sa.Column("solved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("review_due_at", sa.Date(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tracker_id"], ["trackers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("tracker_id", "problem_number", name="uq_log_tracker_problem"),
    )


def downgrade() -> None:
    op.drop_table("problem_logs")
    op.drop_table("daily_assignments")
    op.drop_table("trackers")
    op.drop_table("topics")
    op.drop_table("textbooks")
    op.drop_table("users")
    assignment_status.drop(op.get_bind(), checkfirst=True)
    tracker_status.drop(op.get_bind(), checkfirst=True)
    problem_status.drop(op.get_bind(), checkfirst=True)
