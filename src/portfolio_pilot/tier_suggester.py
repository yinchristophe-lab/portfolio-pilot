"""Management tier suggestion engine.

Maps data signals (snapshot history + op metrics + company profile) to
the ABCD management classification framework, with reasoning.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TierSuggestion:
    tier: str  # A / B / C / D
    confidence: str  # 'auto' | 'suggested'
    reasons: list[str] = field(default_factory=list)
    risk_signals: list[str] = field(default_factory=list)


def suggest_tier(
    snapshots: list,
    op_metrics: Optional[dict] = None,
    company_attrs: Optional[dict] = None,
) -> TierSuggestion:
    """Generate a management tier suggestion from available data.

    Args:
        snapshots: MonthlySnapshot list, newest first.
        op_metrics: Latest OperationalMetrics as dict (optional).
        company_attrs: Dict with stage, equity_pct, board_seat, investment_amount (optional).

    Returns TierSuggestion with tier + reasoning.
    """
    if not snapshots:
        return TierSuggestion(
            tier="B", confidence="suggested",
            reasons=["无月报数据，默认归入B级日常跟进"],
        )

    s = snapshots[0]
    rev = s.revenue
    runway = s.runway_months
    gm = s.gross_margin_pct
    headcount = s.headcount
    ncf = s.net_cash_flow
    rd = s.rd_expense
    opex = s.total_opex
    end_cash = s.ending_cash

    # Derived indicators
    rev_per_head = None
    if rev and headcount and headcount > 0:
        rev_per_head = round(rev / headcount * 12, 1)

    rd_ratio = None
    if rd and opex and opex > 0:
        rd_ratio = round(rd / opex * 100, 1)

    # Trend detection
    rev_declining_3m = _is_revenue_declining(snapshots, 3)
    gm_declining = _is_gm_declining(snapshots, 3, 5)
    cashflow_neg_months = _count_consecutive_neg_cf(snapshots)

    # Company profile
    stage = (company_attrs or {}).get("stage", "")
    equity_pct = (company_attrs or {}).get("equity_pct")
    board_seat = (company_attrs or {}).get("board_seat", False)
    invest_amount = (company_attrs or {}).get("investment_amount")

    reasons = []
    risk_signals = []

    # ── D-level triggers ──
    d_triggers = []

    if runway is not None and runway < 3:
        d_triggers.append(f"现金跑道仅{runway}个月，严重生存危机")
    if runway is not None and runway < 6 and rev_declining_3m:
        op_fund = op_metrics or {}
        has_plan = op_fund.get("has_next_round_plan")
        if has_plan is False:
            d_triggers.append(f"跑道{runway}月+营收连降3个月+无融资计划，复合困境")
    if runway is not None and runway < 6 and cashflow_neg_months >= 6:
        d_triggers.append(f"跑道{runway}月+连续{cashflow_neg_months}月现金净流出，消耗性危机")

    if d_triggers:
        reasons.extend(d_triggers)
        risk_signals = d_triggers
        return TierSuggestion(
            tier="D", confidence="auto",
            reasons=reasons, risk_signals=risk_signals,
        )

    # ── C-level triggers ──
    c_triggers = []

    if runway is not None and runway < 6:
        c_triggers.append(f"跑道{runway}月，考虑退出窗口")

    if rev_declining_3m:
        # Check if equity value > cost (can exit with gain)
        if invest_amount and invest_amount > 0:
            c_triggers.append("营收连续3月下降，且股权账面价值高于成本，满足退出标准3.1")
        else:
            c_triggers.append("营收连续3月下降，关注退出时机")

    if equity_pct is not None and equity_pct < 5 and not board_seat:
        c_triggers.append(f"持股仅{equity_pct}%且无董事席位，影响力低（退出标准3.2）")

    # Late stage but weak growth
    if stage in ("C轮", "D轮", "Pre-IPO", "成长期") and rev_per_head and rev_per_head < 30:
        c_triggers.append(f"后期企业人效仅{rev_per_head}万，增长瓶颈明显")

    if c_triggers:
        reasons.extend(c_triggers)
        risk_signals = c_triggers
        return TierSuggestion(
            tier="C", confidence="suggested",
            reasons=reasons, risk_signals=risk_signals,
        )

    # ── A-level triggers ──
    a_triggers = []

    if (runway is not None and runway >= 18
            and rev_per_head and rev_per_head >= 80
            and not rev_declining_3m):
        a_triggers.append(f"跑道{runway}月+人效{rev_per_head}万，经营指标优秀")
    if gm is not None and gm >= 50 and rev and rev > 500:
        a_triggers.append(f"毛利率{gm}%+月营收{rev:.0f}万，产品竞争力强")
    if rd_ratio is not None and rd_ratio >= 40:
        a_triggers.append(f"研发占比{rd_ratio}%，硬科技投入充足")
    if stage in ("种子轮", "Pre-A轮", "A轮") and rev_per_head and rev_per_head >= 50:
        a_triggers.append(f"早期企业人效{rev_per_head}万，具备体系协同潜力")

    if len(a_triggers) >= 2:
        reasons.extend(a_triggers)
        return TierSuggestion(
            tier="A", confidence="suggested",
            reasons=reasons, risk_signals=[],
        )

    # ── B-level (default) ──
    b_reasons = []
    if runway is not None and runway >= 12:
        b_reasons.append(f"跑道充足（{runway}月），经营平稳")
    elif runway is not None and runway >= 6:
        b_reasons.append(f"跑道{runway}月，正常范围")
    else:
        b_reasons.append("经营数据正常，日常跟进")

    if rev_per_head and rev_per_head >= 30:
        b_reasons.append(f"人效{rev_per_head}万，达标")
    if not rev_declining_3m:
        b_reasons.append("营收趋势稳定")

    reasons.extend(b_reasons)
    return TierSuggestion(
        tier="B", confidence="auto",
        reasons=reasons, risk_signals=[],
    )


# ── Trend detection helpers ──

def _is_revenue_declining(snapshots, months=3):
    revs = []
    for s in snapshots[:months]:
        if s.revenue is not None:
            revs.append(s.revenue)
        else:
            return False
    if len(revs) < months:
        return False
    return all(revs[i] > revs[i+1] for i in range(len(revs)-1))


def _is_gm_declining(snapshots, months=3, min_drop=5):
    gms = []
    for s in snapshots[:months]:
        if s.gross_margin_pct is not None:
            gms.append(s.gross_margin_pct)
        else:
            return False
    if len(gms) < months:
        return False
    declining = all(gms[i] > gms[i+1] for i in range(len(gms)-1))
    total_drop = gms[0] - gms[-1]
    return declining and total_drop >= min_drop


def _count_consecutive_neg_cf(snapshots):
    count = 0
    for s in snapshots:
        if s.net_cash_flow is not None and s.net_cash_flow < 0:
            count += 1
        else:
            break
    return count
