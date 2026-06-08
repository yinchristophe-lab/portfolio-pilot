"""Alert rules engine — automated risk detection from snapshot history and op metrics.

Each rule returns None (pass) or a dict with title, severity, and description.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RuleResult:
    title: str
    severity: str       # 'critical' | 'warning'
    alert_type: str     # '现金流' | '运营效率' | '成长性' | '客户风险' | '融资风险'
    description: str
    rule_id: str


def evaluate_all(snapshots: list, op_metrics: Optional[dict] = None) -> list[RuleResult]:
    """Run all rules against a company's data. Returns triggered alerts."""
    if not snapshots:
        return []
    results = []
    for rule in _RULES:
        res = rule(snapshots, op_metrics)
        if res:
            results.append(res)
    return results


def _runway_critical(snapshots, _opm):
    """跑道不足6个月 — critical."""
    s = snapshots[0]
    r = s.runway_months
    if r is not None and r < 6:
        return RuleResult(
            title=f"现金跑道仅剩 {r} 个月，严重不足",
            severity="critical",
            alert_type="现金流",
            description=f"当前期末现金 {s.ending_cash or '?'}万，月净现金流 {s.net_cash_flow or '?'}万。需立即启动融资或缩减开支。",
            rule_id="runway_critical",
        )
    return None


def _runway_warning(snapshots, _opm):
    """跑道不足12个月 — warning."""
    s = snapshots[0]
    r = s.runway_months
    if r is not None and 6 <= r < 12:
        return RuleResult(
            title=f"现金跑道 {r} 个月，需要关注",
            severity="warning",
            alert_type="现金流",
            description=f"期末现金 {s.ending_cash or '?'}万。建议开始准备融资或延长跑道至12个月以上。",
            rule_id="runway_warning",
        )
    return None


def _cashflow_consecutive_neg(snapshots, _opm):
    """净现金流连续为负."""
    neg_count = 0
    for s in snapshots:
        if s.net_cash_flow is not None and s.net_cash_flow < 0:
            neg_count += 1
        else:
            break
    if neg_count >= 6:
        return RuleResult(
            title=f"连续 {neg_count} 个月净现金流为负",
            severity="critical",
            alert_type="现金流",
            description=f"从 {snapshots[neg_count-1].period} 到 {snapshots[0].period} 每月现金净流出。按此速度消耗储备。",
            rule_id="cashflow_neg_6m",
        )
    if neg_count >= 3:
        return RuleResult(
            title=f"连续 {neg_count} 个月净现金流为负",
            severity="warning",
            alert_type="现金流",
            description=f"从 {snapshots[neg_count-1].period} 开始持续现金净流出，关注消耗速度。",
            rule_id="cashflow_neg_3m",
        )
    return None


def _gross_margin_declining(snapshots, _opm):
    """毛利率连续3个月下降."""
    gms = []
    for s in snapshots:
        if s.gross_margin_pct is not None:
            gms.append(s.gross_margin_pct)
        else:
            break
    if len(gms) >= 3:
        declining = all(gms[i] > gms[i+1] for i in range(min(3, len(gms)-1)))
        if declining and gms[0] - gms[2] >= 5:  # 3-month drop >= 5pp
            return RuleResult(
                title=f"毛利率连续下降：{gms[2]}% → {gms[0]}%（降 {gms[2]-gms[0]:.0f}pp）",
                severity="warning",
                alert_type="运营效率",
                description=f"近3个月毛利率从 {gms[2]}% 降至 {gms[0]}%，可能反映成本上升或定价压力。",
                rule_id="gm_decline_3m",
            )
    return None


def _revenue_declining(snapshots, _opm):
    """营收连续3个月下降."""
    revs = []
    for s in snapshots:
        if s.revenue is not None:
            revs.append(s.revenue)
        else:
            break
    if len(revs) >= 3:
        declining = all(revs[i] > revs[i+1] for i in range(min(3, len(revs)-1)))
        if declining:
            pct = (revs[2] - revs[0]) / revs[2] * 100 if revs[2] > 0 else 0
            return RuleResult(
                title=f"营收连续3个月下降：{snapshots[0].period} 为 {revs[0]:.0f}万（环比降 {abs(pct):.0f}%）",
                severity="warning",
                alert_type="成长性",
                description=f"从 {snapshots[2].period} 到 {snapshots[0].period} 营收持续萎缩。",
                rule_id="rev_decline_3m",
            )
    return None


def _rd_ratio_low(snapshots, _opm):
    """研发占比过低 — 硬科技公司."""
    s = snapshots[0]
    if (s.rd_expense is not None and s.total_opex and s.total_opex > 0
            and s.rd_expense / s.total_opex < 0.30):
        ratio = round(s.rd_expense / s.total_opex * 100, 1)
        return RuleResult(
            title=f"研发占比仅 {ratio}%，低于硬科技公司30%基准",
            severity="warning",
            alert_type="运营效率",
            description=f"研发 {s.rd_expense:.0f}万 / 总费用 {s.total_opex:.0f}万。需关注是否削减了核心技术投入。",
            rule_id="rd_ratio_low",
        )
    return None


def _rev_per_head_low(snapshots, _opm):
    """人效过低."""
    s = snapshots[0]
    if (s.revenue is not None and s.headcount and s.headcount > 0):
        rph = s.revenue / s.headcount * 12  # annualized per-head
        if rph < 30:
            return RuleResult(
                title=f"人效仅 {rph:.0f} 万/人/年，低于30万基准",
                severity="warning",
                alert_type="运营效率",
                description=f"月营收 {s.revenue:.0f}万 / {s.headcount} 人。关注团队规模是否超前于收入增长。",
                rule_id="rev_per_head_low",
            )
    return None


def _cash_burn_and_rev_decline(snapshots, _opm):
    """组合：现金消耗 + 营收下降."""
    runway_trigger = _runway_critical(snapshots, _opm)
    rev_trigger = _revenue_declining(snapshots, _opm)
    if runway_trigger and rev_trigger:
        s = snapshots[0]
        return RuleResult(
            title="双重风险：现金紧张且营收持续下降",
            severity="critical",
            alert_type="融资风险",
            description=f"跑道仅 {s.runway_months} 月，同时营收连续下降。需要立即干预。",
            rule_id="cash_and_rev_decline",
        )
    return None


def _customer_concentration(snapshots, opm):
    """客户集中度风险."""
    if opm and opm.get("top3_combined_pct") is not None:
        pct = opm["top3_combined_pct"]
        if pct > 80:
            return RuleResult(
                title=f"前3大客户占比 {pct}%，高度集中",
                severity="critical",
                alert_type="客户风险",
                description=f"任一客户流失将对营收造成重大冲击。需关注客户多元化和在手订单覆盖度。",
                rule_id="customer_concentration_critical",
            )
        if pct > 60:
            return RuleResult(
                title=f"前3大客户占比 {pct}%，较为集中",
                severity="warning",
                alert_type="客户风险",
                description=f"建议关注客户依赖风险，推动产品和客户多元化。",
                rule_id="customer_concentration_warning",
            )
    return None


def _high_nre_ratio(snapshots, opm):
    """NRE占比过高."""
    if opm and opm.get("nre_rev_pct") is not None:
        pct = opm["nre_rev_pct"]
        if pct > 40:
            return RuleResult(
                title=f"NRE收入占比 {pct}%，产品化程度不足",
                severity="warning",
                alert_type="运营效率",
                description="NRE（一次性工程收入）占比过高表明产品化程度低，收入可复制性弱。",
                rule_id="nre_ratio_high",
            )
    return None


def _no_fundraising_with_short_runway(snapshots, opm):
    """跑道短且无融资计划."""
    runway_trigger = _runway_critical(snapshots, opm)
    if not runway_trigger:
        return None
    if opm and opm.get("has_next_round_plan") is False:
        s = snapshots[0]
        return RuleResult(
            title="跑道不足6个月且无融资计划",
            severity="critical",
            alert_type="融资风险",
            description=f"现金跑道仅剩 {s.runway_months} 个月，但运营数据显示无下一轮融资计划。建议立即沟通。",
            rule_id="no_fundraising_short_runway",
        )
    return None


_RULES = [
    _runway_critical,
    _runway_warning,
    _cashflow_consecutive_neg,
    _gross_margin_declining,
    _revenue_declining,
    _rd_ratio_low,
    _rev_per_head_low,
    _cash_burn_and_rev_decline,
    _customer_concentration,
    _high_nre_ratio,
    _no_fundraising_with_short_runway,
]


def run_rules_for_company(session, company_id: int) -> list:
    """Run all alert rules for one company, create/deduplicate alerts. Returns new Alert objects."""
    from portfolio_pilot.models import Company, MonthlySnapshot, OperationalMetrics, Alert
    from datetime import timezone, datetime

    company = session.query(Company).filter_by(id=company_id).first()
    if not company:
        return []

    snapshots = (
        session.query(MonthlySnapshot)
        .filter_by(company_id=company_id, status="complete")
        .order_by(MonthlySnapshot.period.desc())
        .limit(12)
        .all()
    )
    if not snapshots:
        return []

    opm = (
        session.query(OperationalMetrics)
        .filter_by(company_id=company_id)
        .order_by(OperationalMetrics.period.desc())
        .first()
    )
    opm_dict = None
    if opm:
        opm_dict = {
            "nre_rev_pct": opm.nre_rev_pct,
            "product_rev_pct": opm.product_rev_pct,
            "top3_combined_pct": opm.top3_combined_pct,
            "contract_backlog": opm.contract_backlog,
            "has_next_round_plan": opm.has_next_round_plan,
            "yield_pct": opm.yield_pct,
        }

    results = evaluate_all(snapshots, opm_dict)

    # Get existing active alert rule_ids for this company to avoid duplicates
    existing_rule_ids = {
        a.rule_id for a in
        session.query(Alert).filter(
            Alert.company_id == company_id,
            Alert.is_active == True,
            Alert.rule_id.isnot(None),
        ).all()
    }

    new_alerts = []
    now = datetime.now(timezone.utc)
    for r in results:
        if r.rule_id in existing_rule_ids:
            continue
        alert = Alert(
            company_id=company_id,
            alert_type=r.alert_type,
            severity=r.severity,
            title=r.title,
            description=r.description,
            rule_id=r.rule_id,
            is_active=True,
            created_at=now,
        )
        session.add(alert)
        new_alerts.append(alert)
        existing_rule_ids.add(r.rule_id)

    if new_alerts:
        session.flush()
    return new_alerts
