"""Operational metrics — supplementary KPIs from portfolio companies.

These are collected separately from the three financial statements,
typically via a quarterly Excel template that companies fill out.
"""

from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from portfolio_pilot.models.base import Base, TimestampMixin, UUIDMixin


class OperationalMetrics(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "operational_metrics"
    __table_args__ = (
        UniqueConstraint("company_id", "period", name="uq_opmetrics_company_period"),
    )

    company_id: Mapped[str] = mapped_column(
        String(12), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM

    # Revenue breakdown (%)
    product_rev_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    nre_rev_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    service_rev_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    subsidy_rev_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    other_rev_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Customer concentration (%)
    top1_customer_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    top2_customer_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    top3_customer_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    top3_combined_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Order backlog
    contract_backlog: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 万元
    intended_orders: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 万元
    backlog_coverage_months: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Production (manufacturing companies)
    capacity_utilization_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    yield_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    on_time_delivery_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Fundraising outlook
    has_next_round_plan: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    expected_round_date: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)  # YYYY-MM
    target_round_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 万元
    has_lead_investor_hint: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    fundraising_progress: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Key concerns
    key_concerns: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    company = relationship("Company", back_populates="operational_metrics")

    def __repr__(self):
        return f"<OperationalMetrics {self.company_id} {self.period}>"
