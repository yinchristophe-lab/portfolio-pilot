"""Fundraising rounds — financing history timeline per company."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from portfolio_pilot.models.base import Base, TimestampMixin, UUIDMixin


ROUND_NAMES = [
    "种子轮",
    "天使轮",
    "Pre-A轮",
    "A轮",
    "A+轮",
    "B轮",
    "B+轮",
    "C轮",
    "C+轮",
    "D轮及以后",
    "成长期",
    "Pre-IPO",
    "战略融资",
    "其他",
]


class FundraisingRound(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "fundraising_rounds"

    company_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )

    round_name: Mapped[str] = mapped_column(String(64), nullable=False)  # 轮次名称
    round_date: Mapped[Optional[datetime]] = mapped_column(Date, nullable=True)  # 交割日期

    # 本轮整体
    total_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 本轮融资总额（万元）
    pre_money_valuation: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 投前估值（万元）
    post_money_valuation: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 投后估值（万元）

    # 我方参与
    our_participation: Mapped[bool] = mapped_column(Boolean, default=False)  # 我方是否参与本轮
    our_investment: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 我方投资金额（万元）
    equity_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 本轮后我方持股（%）

    # 投资方
    lead_investor: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)  # 领投方
    co_investors: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 跟投方

    # 投后
    board_seat: Mapped[bool] = mapped_column(Boolean, default=False)  # 本轮是否获得董事席位

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    company = relationship("Company", back_populates="fundraising_rounds")

    def __repr__(self):
        return f"<FundraisingRound {self.company_id} {self.round_name}>"
