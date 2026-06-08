"""Communication log — doubles as audit trail."""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from portfolio_pilot.models.base import Base, TimestampMixin, UUIDMixin


class CommunicationLog(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "communication_logs"

    company_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="lark")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action_items: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    follow_up_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    follow_up_done: Mapped[bool] = mapped_column(Boolean, default=False)

    company = relationship("Company", back_populates="comm_logs")

    def __repr__(self):
        return f"<CommLog {self.company_id} {self.date.date()}>"
