"""AI monthly management summary generator.

Takes a company's latest financial and operational data, sends it to DeepSeek,
and returns a structured Chinese-language analysis: highlights, risks, traffic
light recommendation, and suggested actions.
"""

import json
from dataclasses import dataclass, field
from typing import Optional

from portfolio_pilot.ai.analyzer import _get_client


@dataclass
class MonthlySummary:
    success: bool
    analysis: str = ""          # 3-5 sentence Chinese analysis
    traffic_light: str = ""     # green / yellow / red
    risks: list[str] = field(default_factory=list)  # bullet-point risks
    error: str = ""


SUMMARY_PROMPT = """You are a senior portfolio manager at a hard-tech VC fund. Analyze the provided company data and produce a concise management summary in Chinese.

Return ONLY valid JSON:
{
  "analysis": "3-5句中文经营分析，覆盖本月亮点、风险趋势、和上月的关键变化",
  "traffic_light": "green/yellow/red",
  "risks": ["风险1", "风险2"]
}

Analysis guidelines:
- If revenue grew while costs stayed controlled → highlight operational leverage
- If cash runway is below 6 months → flag as urgent; below 12 → note as concern
- If gross margin is trending up → note process/yield improvement; trending down → flag pricing/cost pressure
- If R&D ratio is below 30% for a hard-tech company → question innovation capacity
- If top-3 customer concentration > 60% → flag dependency risk
- If NRE % of revenue > 40% → note productization challenge
- Compare current period to the previous 1-2 periods for trend direction
- Be specific: mention actual numbers and direction, not just "revenue grew"
- If data is sparse, focus on what IS available, don't invent concerns
- traffic_light: green=healthy trajectory, yellow=watch areas exist, red=urgent intervention needed
"""


def generate_summary(
    company_name: str,
    sector: str,
    stage: str,
    current_period: str,
    snapshots: list[dict],
    op_metrics: Optional[dict] = None,
    model: str = "deepseek-v4-flash",
) -> MonthlySummary:
    """Generate an AI monthly management summary.

    Args:
        company_name: Company name in Chinese.
        sector: Industry sector.
        stage: Funding stage.
        current_period: The period being analyzed (YYYY-MM).
        snapshots: List of recent snapshot dicts, newest first (3-4 periods).
                   Each dict should have: period, revenue, cogs, gross_margin_pct,
                   rd_expense, sales_mgmt_expense, total_opex, beginning_cash,
                   ending_cash, net_cash_flow, runway_months, headcount,
                   accounts_receivable.
        op_metrics: Optional operational metrics dict with: product_rev_pct,
                    nre_rev_pct, top3_combined_pct, contract_backlog, etc.
        model: DeepSeek model name.
    """
    client = _get_client()

    # Build a compact data summary for the AI
    lines = [
        f"公司: {company_name} | 赛道: {sector} | 阶段: {stage}",
        f"分析周期: {current_period}",
        "",
        "=== 财务数据（万元）===",
    ]

    for s in snapshots:
        rev = s.get("revenue", "-")
        gm = s.get("gross_margin_pct", "-")
        rd = s.get("rd_expense", "-")
        sm = s.get("sales_mgmt_expense", "-")
        opex = s.get("total_opex", "-")
        ncf = s.get("net_cash_flow", "-")
        end_cash = s.get("ending_cash", "-")
        runway = s.get("runway_months", "-")
        hc = s.get("headcount", "-")
        ar = s.get("accounts_receivable", "-")

        rd_ratio = ""
        if isinstance(rd, (int, float)) and isinstance(opex, (int, float)) and opex > 0:
            rd_ratio = f" | 研发占比{rd/opex*100:.0f}%"

        rev_head = ""
        if isinstance(rev, (int, float)) and isinstance(hc, (int, float)) and hc > 0:
            rev_head = f" | 人效{rev*12/hc:.0f}万/人/年"

        lines.append(
            f"{s.get('period', '?')}: 营收{rev} | 毛利率{gm}% | "
            f"研发{rd} | 销管{sm} | 费用合计{opex}{rd_ratio} | "
            f"净现金流{ncf} | 期末现金{end_cash} | 跑道{runway}月 | "
            f"人数{hc}{rev_head} | 应收{ar}"
        )

    if op_metrics:
        lines.append("")
        lines.append("=== 运营指标 ===")
        om = op_metrics
        parts = []
        if om.get("nre_rev_pct") is not None:
            parts.append(f"NRE占比{om['nre_rev_pct']}%")
        if om.get("product_rev_pct") is not None:
            parts.append(f"产品收入{om['product_rev_pct']}%")
        if om.get("top3_combined_pct") is not None:
            parts.append(f"前3客户{om['top3_combined_pct']}%")
        if om.get("contract_backlog") is not None:
            parts.append(f"在手订单{om['contract_backlog']}万")
        if om.get("yield_pct") is not None:
            parts.append(f"良率{om['yield_pct']}%")
        if om.get("has_next_round_plan") is not None:
            parts.append(f"计划融资:{'是' if om['has_next_round_plan'] else '否'}")
        if om.get("key_concerns"):
            parts.append(f"重点关注:{om['key_concerns']}")
        lines.append(" | ".join(parts))

    user_message = "\n".join(lines)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SUMMARY_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
            max_tokens=1000,
        )

        raw = response.choices[0].message.content or ""
        return _parse_summary(raw)

    except Exception as e:
        # Fallback: try without json_object
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SUMMARY_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.3,
                max_tokens=1000,
            )
            raw = response.choices[0].message.content or ""
            return _parse_summary(raw)
        except Exception as e2:
            return MonthlySummary(success=False, error=str(e2))


def _parse_summary(raw: str) -> MonthlySummary:
    """Parse LLM JSON response into MonthlySummary."""
    json_str = raw.strip()
    if json_str.startswith("```"):
        import re
        json_str = re.sub(r"^```\w*\n", "", json_str)
        json_str = re.sub(r"\n```$", "", json_str)

    try:
        data = json.loads(json_str)
        return MonthlySummary(
            success=True,
            analysis=data.get("analysis", ""),
            traffic_light=data.get("traffic_light", ""),
            risks=data.get("risks", []),
        )
    except json.JSONDecodeError as e:
        return MonthlySummary(success=False, error=f"JSON parse error: {e}")
