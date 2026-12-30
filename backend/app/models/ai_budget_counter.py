"""Shared PostgreSQL atomic rate-limit & daily budget counters for AI fallback."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiBudgetCounter(Base):
    """Shared atomic per-minute RPM and UTC daily call counters across workers."""

    __tablename__ = "ai_budget_counters"
    __table_args__ = (
        CheckConstraint(
            "window_kind IN ('minute', 'day')",
            name="ck_ai_budget_window_kind",
        ),
        CheckConstraint(
            "call_count >= 0",
            name="ck_ai_budget_call_count_nonneg",
        ),
    )

    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    window_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    window_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    call_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
