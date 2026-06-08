"""AI analysis service for uploaded portfolio documents.

Sends parsed document text to LLM, returns structured portfolio data
mapped to existing data models (Company, MonthlySnapshot, FundraisingRound, etc.).
Uses DeepSeek API (OpenAI-compatible).
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from openai import OpenAI

_client: Optional[OpenAI] = None


def _load_env() -> dict:
    """Load .env file from project root."""
    env_file = Path(__file__).resolve().parents[3] / ".env"
    env = {}
    if env_file.exists():
        with open(env_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    return env


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        env = _load_env()
        api_key = env.get("DEEPSEEK_API_KEY", os.environ.get("DEEPSEEK_API_KEY", ""))
        base_url = env.get("DEEPSEEK_BASE_URL", os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        _client = OpenAI(api_key=api_key, base_url=base_url)
    return _client


@dataclass
class ExtractedCompany:
    name: str
    slug_hint: str  # Suggested URL slug
    sector: str = ""
    stage: str = ""
    description: str = ""
    founded_year: Optional[int] = None
    city: str = ""
    traffic_light: str = "yellow"  # green/yellow/red
    confidence: float = 1.0

    # Investment summary
    investment_round: str = ""
    investment_amount: Optional[float] = None
    post_money_valuation: Optional[float] = None
    equity_pct: Optional[float] = None
    investment_date: Optional[str] = None
    lead_investor: str = ""

    # Financial summary
    annual_revenue: Optional[float] = None
    annual_revenue_growth: Optional[float] = None
    annual_net_profit: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    ending_cash: Optional[float] = None
    accounts_receivable: Optional[float] = None
    headcount: Optional[int] = None

    # Extracted fundraising rounds
    fundraising_rounds: list[dict] = field(default_factory=list)

    # Extracted monthly snapshots
    monthly_snapshots: list[dict] = field(default_factory=list)

    # Extracted alerts
    alerts: list[dict] = field(default_factory=list)

    # Extracted operational metrics (from Excel template)
    operational_metrics: list[dict] = field(default_factory=list)

    # Raw matched text for preview
    source_snippets: list[str] = field(default_factory=list)


@dataclass
class AnalysisResult:
    success: bool
    companies: list[ExtractedCompany] = field(default_factory=list)
    raw_response: str = ""
    error: str = ""


SYSTEM_PROMPT = """You are a portfolio management AI for a hard-tech VC fund. Analyze the provided document and extract structured data about portfolio companies.

The fund invests in: semiconductors, quantum computing, AI, aerospace, photonics, materials, thermal management.

Return ONLY valid JSON in this exact structure:
{
  "companies": [
    {
      "name": "公司全称",
      "city": "城市",
      "sector": "行业赛道 (半导体/量子计算/新材料/高端装备/知识产权服务/其他)",
      "stage": "融资阶段 (种子轮/天使轮/A轮/B轮/成长期/Pre-IPO/其他)",
      "founded_year": 2019 or null,
      "description": "3-5句公司核心业务和市场地位概述，用中文",
      "traffic_light": "green/yellow/red — 基于营收增长、盈利能力、现金流和风险综合判断",

      "investment_round": "我方参与的轮次名称",
      "investment_amount": 投资总额万元number或null,
      "post_money_valuation": 投后估值万元number或null,
      "equity_pct": 持股百分比number或null,
      "investment_date": "YYYY-MM-DD"或null,
      "lead_investor": "领投方名称",

      "annual_revenue": 最近年度营收万元number或null,
      "annual_revenue_growth": 营收同比增速%number或null,
      "annual_net_profit": 最近年度净利润万元number或null,
      "gross_margin_pct": 毛利率%number或null,
      "ending_cash": 期末现金万元number或null,
      "headcount": 员工人数number或null,

      "fundraising_rounds": [
        {
          "round_name": "轮次名",
          "round_date": "YYYY-MM-DD",
          "total_amount": 融资金额万元,
          "post_money_valuation": 投后估值万元或null,
          "our_investment": 我方出资万元或null,
          "equity_pct": 持股%或null,
          "lead_investor": "领投方",
          "co_investors": "跟投方",
          "notes": "备注"
        }
      ],
      "monthly_snapshots": [
        {
          "period": "YYYY-MM",
          "revenue": 营收万元或null,
          "cogs": 营业成本万元或null,
          "rd_expense": 研发费用万元或null,
          "sales_mgmt_expense": 销管费用万元或null,
          "accounts_receivable": 应收账款万元或null,
          "beginning_cash": 期初现金万元或null,
          "ending_cash": 期末现金万元或null,
          "headcount": 人数或null,
          "key_events": "当月关键事件",
          "sentiment": "positive/neutral/concerned/very_positive"
        }
      ],
      "alerts": [
        {
          "alert_type": "经营预警/融资预警/团队预警/合规预警",
          "severity": "warning/critical/info",
          "title": "预警标题",
          "description": "预警详情"
        }
      ],
      "operational_metrics": [
        {
          "period": "YYYY-MM",
          "product_rev_pct": 产品销售收入占比%或null,
          "nre_rev_pct": NRE一次性工程费占比%或null,
          "service_rev_pct": 技术服务收入占比%或null,
          "subsidy_rev_pct": 政府补贴占比%或null,
          "other_rev_pct": 其他收入占比%或null,
          "top1_customer_pct": 第一大客户收入占比%或null,
          "top2_customer_pct": 第二大客户收入占比%或null,
          "top3_customer_pct": 第三大客户收入占比%或null,
          "top3_combined_pct": 前三客户合计占比%或null,
          "contract_backlog": 已签合同未执行金额万元或null,
          "intended_orders": 意向订单金额万元或null,
          "backlog_coverage_months": 在手订单覆盖月数或null,
          "capacity_utilization_pct": 产能利用率%或null,
          "yield_pct": 综合良率%或null,
          "on_time_delivery_pct": 交付准时率%或null,
          "has_next_round_plan": true/false或null,
          "expected_round_date": "YYYY-MM"或null,
          "target_round_amount": 目标融资金额万元或null,
          "has_lead_investor_hint": "领投方意向"或null,
          "fundraising_progress": "融资进展描述"或null,
          "key_concerns": "重点事项"或null
        }
      ]
    }
  ]
}

Rules:
1. Company name must match the document EXACTLY. Extract EVERY company found — do not skip any.
2. Monetary values in 万元 (RMB). If document uses 亿元 or other units, convert: 1亿=10000万.
3. TABLES ARE THE PRIMARY DATA SOURCE. For each table found:
   - Scan EVERY row for financial data by period. Each row with a distinct date/period → one monthly_snapshot.
   - Common column headers: 营业收入/营收→revenue, 营业成本→cogs, 研发费用→rd_expense, 销管费用→sales_mgmt_expense, 期初现金/货币资金→beginning_cash, 期末现金→ending_cash, 人数/员工→headcount
   - If a table shows 12-month/quarterly data, create 12 (or more) snapshots. Do NOT summarize — extract each period individually.
4. Fundraising rounds: extract ALL rounds found, not just the latest. Look for both tables and text mentions.
5. Alerts: extract ANY red flags found — cash running low (<6 months runway), revenue declining, team instability, regulatory risks, pending lawsuits, customer concentration, product delays.
6. traffic_light: green=strong revenue growth + profitable or near-profitable + healthy cash; yellow=flat or slow growth, cash adequate but not abundant; red=declining revenue, negative margins, or cash <6 months.
7. slug_hint: English transliteration of company name, lowercase, hyphens between words.
8. Use null for genuinely unknown values; use 0 only when the document explicitly says zero. Empty strings "" for missing text fields.
9. Description: 3-5 sentences in Chinese summarizing core business, competitive position, and key differentiators.
10. Operational metrics: If the document is an Excel operational metrics template (containing revenue breakdown, customer concentration, order backlog, etc.), extract the operational_metrics array. Map field values as-is. Boolean fields: "是"/"true" → true, "否"/"false" → false. All percentages are raw numbers (e.g., "65%" → 65, not 0.65). Monetary amounts in 万元.
"""


def analyze_document(text: str, tables_text: str = "", model: str = "deepseek-v4-flash") -> AnalysisResult:
    """Send parsed document text to LLM for structured extraction.

    Args:
        text: The full text of the document.
        tables_text: Pre-formatted table data as text.
        model: DeepSeek model to use (deepseek-chat or deepseek-reasoner).
    """
    client = _get_client()

    # Truncate if too large (model context window safety)
    max_chars = 30000
    combined = text + "\n\n=== TABLES ===\n" + tables_text
    if len(combined) > max_chars:
        combined = combined[:max_chars] + "\n\n[文档过长，已截断...]"

    try:
        # DeepSeek supports response_format json_object
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": combined},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
            max_tokens=4000,
        )

        raw = response.choices[0].message.content or ""
        return _parse_response(raw)

    except Exception as e:
        # Fallback: try without json_object if not supported
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": combined},
                ],
                temperature=0.1,
                max_tokens=4000,
            )
            raw = response.choices[0].message.content or ""
            return _parse_response(raw)
        except Exception as e2:
            return AnalysisResult(success=False, error=str(e2))


def _parse_response(raw: str) -> AnalysisResult:
    """Parse LLM JSON response into AnalysisResult."""
    # Strip markdown code fences if present
    json_str = raw.strip()
    if json_str.startswith("```"):
        json_str = re.sub(r"^```\w*\n", "", json_str)
        json_str = re.sub(r"\n```$", "", json_str)

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        return AnalysisResult(success=False, error=f"JSON parse error: {e}", raw_response=raw)

    companies = []
    for c in data.get("companies", []):
        try:
            companies.append(ExtractedCompany(
                name=c.get("name", ""),
                slug_hint=c.get("name", "").strip().lower().replace(" ", "-"),
                sector=c.get("sector", ""),
                stage=c.get("stage", ""),
                description=c.get("description", ""),
                founded_year=c.get("founded_year"),
                city=c.get("city", ""),
                traffic_light=c.get("traffic_light", "yellow"),
                investment_round=c.get("investment_round", ""),
                investment_amount=c.get("investment_amount"),
                post_money_valuation=c.get("post_money_valuation"),
                equity_pct=c.get("equity_pct"),
                investment_date=c.get("investment_date"),
                lead_investor=c.get("lead_investor", ""),
                annual_revenue=c.get("annual_revenue"),
                annual_revenue_growth=c.get("annual_revenue_growth"),
                annual_net_profit=c.get("annual_net_profit"),
                gross_margin_pct=c.get("gross_margin_pct"),
                ending_cash=c.get("ending_cash"),
                accounts_receivable=c.get("accounts_receivable"),
                headcount=c.get("headcount"),
                fundraising_rounds=c.get("fundraising_rounds", []),
                monthly_snapshots=c.get("monthly_snapshots", []),
                alerts=c.get("alerts", []),
                operational_metrics=c.get("operational_metrics", []),
            ))
        except Exception as e:
            companies.append(ExtractedCompany(
                name=c.get("name", f"Parse error: {e}"),
                slug_hint="error",
                confidence=0.0,
            ))

    return AnalysisResult(success=True, companies=companies, raw_response=raw)
