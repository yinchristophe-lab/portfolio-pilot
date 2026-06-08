"""Company model — the central entity."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from portfolio_pilot.models.base import Base, TimestampMixin, UUIDMixin


SECTORS = [
    "半导体",
    "光通讯",
    "数字AI",
    "物理AI",
    "航空航天",
    "量子计算",
    "热管理",
    "新能源",
    "生物技术",
    "新材料",
    "其他",
]

STAGES = [
    "种子轮",
    "Pre-A轮",
    "A轮",
    "B轮",
    "C轮及以后",
    "成长期",
    "Pre-IPO",
]

STATUSES = ["在管", "已退出", "已核销", "储备中"]


class Company(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    sector: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    founded_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, default="China")
    city: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="在管", index=True)

    # Investment info (single round — one record per portfolio company)
    investment_round: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    investment_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    post_money_valuation: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    equity_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    investment_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    board_seat: Mapped[bool] = mapped_column(Boolean, default=False)

    # Contacts stored as JSON array
    contacts: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    current_traffic_light: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    management_tier: Mapped[Optional[str]] = mapped_column(String(4), nullable=True, index=True)  # A/B/C/D
    management_tier_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    snapshots = relationship("MonthlySnapshot", back_populates="company", cascade="all, delete-orphan")
    fundraising_rounds = relationship("FundraisingRound", back_populates="company", cascade="all, delete-orphan", order_by="FundraisingRound.round_date")
    comm_logs = relationship("CommunicationLog", back_populates="company", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="company", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="company", cascade="all, delete-orphan")
    operational_metrics = relationship("OperationalMetrics", back_populates="company", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Company {self.name} ({self.stage})>"
