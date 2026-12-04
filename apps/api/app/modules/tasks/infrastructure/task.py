from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    func, Integer, Boolean,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.infrastructure.database.base import Base
from app.modules.planning.infrastructure.task_time_block import TaskTimeBlock


class Task(Base):
    __tablename__ = "tasks"

    __table_args__ = (
        CheckConstraint(
            "estimated_minutes > 0",
            name="ck_task_estimated_minutes",
        ),
        CheckConstraint(
            "priority BETWEEN 1 AND 3",
            name="ck_task_priority",
        ),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'cancelled')",
            name="ck_task_status",
        ),
        CheckConstraint(
            "preferred_end_at > earliest_start_at",
            name="ck_task_preferred_window",
        ),
        CheckConstraint(
            "deadline_at > earliest_start_at",
            name="ck_task_deadline_window",
        ),
        Index("ix_task_user_status", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(
        String(500)
    )
    estimated_minutes: Mapped[int]

    earliest_start_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    preferred_end_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="pending",
        server_default="pending",
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        default=2,
        server_default="2",
        nullable=False,
    )

    allow_split: Mapped[bool] = mapped_column(
        Boolean,
        server_default="false",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    time_blocks: Mapped[list[TaskTimeBlock]] = relationship(
        back_populates="task",
    )
