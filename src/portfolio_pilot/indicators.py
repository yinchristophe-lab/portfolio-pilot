"""Financial indicators computed from MonthlySnapshot history.

Seven first-layer indicators derivable from the three financial statements
without requiring extra data from portfolio companies.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Indicator:
    key: str
    label: str
    current_value: Optional[float] = None
    previous_value: Optional[float] = None
    yoy_value: Optional[float] = None
    unit: str = ""
    trend_direction: str = "flat"  # up / down / flat
    is_good: Optional[bool] = None  # True=trend is favorable, None=neutral
    status: str = "none"  # green / yellow / red / none
    note: str = ""


def compute_indicators(snapshots: list) -> list[Indicator]:
    """Compute all 7 first-layer indicators from a company's snapshot history.

    Args:
        snapshots: List of MonthlySnapshot ordered by period desc (newest first).
                   Expects at least 1 snapshot.

    Returns:
        List of 7 Indicator dataclasses.
    """
    if not snapshots:
        return [_empty_indicator(k, l, u) for k, l, u in INDICATOR_DEFS]

    current = snapshots[0]

    # Build lookup: period -> snapshot
    by_period = {s.period: s for s in snapshots}

    # Previous month
    prev_period = _offset_month(current.period, -1)
    prev = by_period.get(prev_period)

    # Same month last year
    yoy_period = _offset_month(current.period, -12)
    yoy = by_period.get(yoy_period)

    indicators = []

    # 1. Monthly net cash flow
    ind = _build_indicator("net_cash_flow", current.net_cash_flow,
                           prev.net_cash_flow if prev else None,
                           yoy.net_cash_flow if yoy else None, "万元")
    ind.is_good = ind.current_value is not None and ind.current_value >= 0
    ind.status = _threshold_light(ind.current_value, good_min=0, warn_min=-50)
    indicators.append(ind)

    # 2. Runway (months)
    ind = _build_indicator("runway_months", current.runway_months,
                           prev.runway_months if prev else None,
                           yoy.runway_months if yoy else None, "月")
    if ind.current_value is not None:
        ind.is_good = ind.current_value >= 12
        ind.status = _threshold_light(ind.current_value, good_min=12, warn_min=6)
        if ind.current_value < 6:
            ind.note = "融资紧迫"
        elif ind.current_value < 12:
            ind.note = "需关注"
    indicators.append(ind)

    # 3. R&D expense ratio: rd_expense / total_opex * 100
    rd_ratio = _safe_ratio(current.rd_expense, current.total_opex, 100)
    rd_ratio_prev = _safe_ratio(prev.rd_expense if prev else None,
                                prev.total_opex if prev else None, 100)
    rd_ratio_yoy = _safe_ratio(yoy.rd_expense if yoy else None,
                               yoy.total_opex if yoy else None, 100)
    ind = _build_indicator("rd_ratio", rd_ratio, rd_ratio_prev, rd_ratio_yoy, "%")
    ind.is_good = ind.current_value is not None and ind.current_value >= 50
    ind.status = _threshold_light(ind.current_value, good_min=50, warn_min=30)
    indicators.append(ind)

    # 4. SG&A growth vs revenue growth (YoY)
    sga_growth = _yoy_growth(current.sales_mgmt_expense, yoy.sales_mgmt_expense if yoy else None)
    rev_growth = current.revenue_growth_yoy  # Already stored YoY
    # The gap: revenue growth - SG&A growth. Positive = revenue growing faster (good)
    gap = None
    if rev_growth is not None and sga_growth is not None:
        gap = round(rev_growth - sga_growth, 1)
    gap_prev = None
    if prev and prev.revenue_growth_yoy is not None:
        sga_growth_prev = None
        prev_yoy_period = _offset_month(prev.period, -12)
        prev_yoy = by_period.get(prev_yoy_period)
        if prev_yoy:
            sga_growth_prev = _yoy_growth(prev.sales_mgmt_expense, prev_yoy.sales_mgmt_expense)
            if prev.revenue_growth_yoy is not None and sga_growth_prev is not None:
                gap_prev = round(prev.revenue_growth_yoy - sga_growth_prev, 1)
    ind = _build_indicator("sga_vs_rev", gap, gap_prev, None, "pp")
    if gap is not None:
        ind.is_good = gap >= 0
        ind.status = _threshold_light(gap, good_min=0, warn_min=-10)
        ind.note = f"营收增速{rev_growth:+.0f}% vs 销管增速{sga_growth:+.0f}%" if rev_growth is not None and sga_growth is not None else ""
    indicators.append(ind)

    # 5. Gross margin trend
    gm_6m_ago = None
    if len(snapshots) >= 6:
        period_6m = _offset_month(current.period, -6)
        snap_6m = by_period.get(period_6m)
        if snap_6m:
            gm_6m_ago = snap_6m.gross_margin_pct
    ind = _build_indicator("gross_margin", current.gross_margin_pct,
                           prev.gross_margin_pct if prev else None,
                           gm_6m_ago, "%")
    if ind.current_value is not None:
        ind.is_good = ind.current_value >= 30
        ind.status = _threshold_light(ind.current_value, good_min=40, warn_min=20)
        if ind.trend_direction == "up":
            ind.note = "改善中"
        elif ind.trend_direction == "down" and ind.current_value < 30:
            ind.note = "毛利率持续下滑，关注良率/定价"
    indicators.append(ind)

    # 6. AR turnover days: AR / (revenue / 30)
    ar_days = None
    ar_days_prev = None
    if current.accounts_receivable is not None and current.revenue and current.revenue > 0:
        ar_days = round(current.accounts_receivable / (current.revenue / 30), 1)
    if prev and prev.accounts_receivable is not None and prev.revenue and prev.revenue > 0:
        ar_days_prev = round(prev.accounts_receivable / (prev.revenue / 30), 1)
    ind = _build_indicator("ar_days", ar_days, ar_days_prev, None, "天")
    if ind.current_value is not None:
        ind.is_good = ind.current_value <= 90
        ind.status = _threshold_light(ind.current_value, good_max=60, warn_max=120)
    indicators.append(ind)

    # 7. Revenue per employee (万元/人, annualized)
    rev_per_head = None
    rev_per_head_prev = None
    if current.headcount and current.headcount > 0 and current.revenue:
        rev_per_head = round(current.revenue / current.headcount * 12, 1)
    if prev and prev.headcount and prev.headcount > 0 and prev.revenue:
        rev_per_head_prev = round(prev.revenue / prev.headcount * 12, 1)
    ind = _build_indicator("rev_per_head", rev_per_head, rev_per_head_prev, None, "万/人/年")
    if ind.current_value is not None:
        ind.is_good = ind.current_value >= 50
        ind.status = _threshold_light(ind.current_value, good_min=50, warn_min=20)
    indicators.append(ind)

    return indicators


INDICATOR_DEFS = [
    ("net_cash_flow", "月度净现金流", "万元"),
    ("runway_months", "现金跑道", "月"),
    ("rd_ratio", "研发费用占比", "%"),
    ("sga_vs_rev", "营收-销管增速差", "pp"),
    ("gross_margin", "毛利率", "%"),
    ("ar_days", "应收账款周转", "天"),
    ("rev_per_head", "人效", "万/人/年"),
]


def _empty_indicator(key: str, label: str, unit: str) -> Indicator:
    return Indicator(key=key, label=label, unit=unit)


def _build_indicator(key: str, current: Optional[float], previous: Optional[float],
                     yoy: Optional[float], unit: str) -> Indicator:
    """Create an indicator with trend direction computed."""
    trend = "flat"
    if current is not None and previous is not None:
        if current > previous + 0.01:
            trend = "up"
        elif current < previous - 0.01:
            trend = "down"

    # Find label from defs
    label = key
    for k, l, u in INDICATOR_DEFS:
        if k == key:
            label = l
            break

    return Indicator(
        key=key, label=label, unit=unit,
        current_value=current, previous_value=previous, yoy_value=yoy,
        trend_direction=trend,
    )


def _safe_ratio(numerator, denominator, multiplier=100):
    if numerator is not None and denominator and denominator > 0:
        return round(numerator / denominator * multiplier, 1)
    return None


def _yoy_growth(current, year_ago):
    if current is not None and year_ago is not None and year_ago > 0:
        return round((current - year_ago) / year_ago * 100, 1)
    return None


def _offset_month(period: str, offset: int) -> str:
    """Offset a YYYY-MM period by N months."""
    year, month = period.split("-")
    y, m = int(year), int(month)
    m += offset
    while m > 12:
        m -= 12
        y += 1
    while m < 1:
        m += 12
        y -= 1
    return f"{y:04d}-{m:02d}"


def _threshold_light(value, good_min=None, good_max=None, warn_min=None, warn_max=None) -> str:
    """Three-color traffic light based on thresholds.

    For 'higher is better' metrics: use good_min, warn_min.
    For 'lower is better' metrics: use good_max, warn_max.
    """
    if value is None:
        return "none"

    if good_max is not None:
        # Lower is better (e.g., AR days)
        if value <= good_max:
            return "green"
        if warn_max is not None and value >= warn_max:
            return "red"
        return "yellow"

    if good_min is not None:
        # Higher is better (e.g., margin, revenue per head)
        if value >= good_min:
            return "green"
        if warn_min is not None and value <= warn_min:
            return "red"
        return "yellow"

    return "none"
