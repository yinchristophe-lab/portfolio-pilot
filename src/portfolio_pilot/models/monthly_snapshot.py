"""Monthly snapshot — the heartbeat table."""

from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from portfolio_pilot.models.base import Base, TimestampMixin, UUIDMixin


class MonthlySnapshot(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "monthly_snapshots"
    __table_args__ = (
        UniqueConstraint("company_id", "period", name="uq_snapshot_company_period"),
    )

    company_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM

    # 损益
    revenue: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 营业收入（万元）
    revenue_growth_yoy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 营收同比增速（%）
    revenue_growth_mom: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 营收环比增速（%）
    cogs: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 营业成本（万元）
    gross_margin_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 毛利率（%）— 自动算

    # 费用
    rd_expense: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 研发费用（万元）
    sales_mgmt_expense: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 销售及管理费用（万元）
    total_opex: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 费用合计（万元）— 自动算

    # 资产负债表补充
    accounts_receivable: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 应收账款（万元）

    # 现金
    beginning_cash: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 期初现金余额（万元）
    ending_cash: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 期末现金余额（万元）
    net_cash_flow: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 月净现金流（万元）— 自动算
    runway_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 现金跑道（月）— 自动算

    # Team
    headcount: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    headcount_change: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Qualitative
    key_events: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    founder_sentiment: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    asks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    highlights: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lowlights: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # AI analysis
    traffic_light: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    ai_light: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    ai_analysis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_risks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Status: draft (quick entry) or complete
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="complete")
    prepared_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    company = relationship("Company", back_populates="snapshots")

    def __repr__(self):
        return f"<Snapshot {self.company_id} {self.period}>"
