"""FastAPI web application for Portfolio Pilot."""

from datetime import datetime, timezone
from pathlib import Path

import json
import shutil
import tempfile
from pathlib import Path as PathLib

from fastapi import FastAPI, Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import joinedload

from portfolio_pilot.utils.db import get_session
from portfolio_pilot.utils.config import PROJECT_ROOT
from portfolio_pilot.utils.parsers import parse_file
from portfolio_pilot.models import Company, MonthlySnapshot, FundraisingRound, CommunicationLog, Document, Alert, OperationalMetrics

import uvicorn

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Portfolio Pilot", redirect_slashes=False)

try:
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
except RuntimeError:
    pass  # Already mounted (reload scenario)


@app.on_event("startup")
def _startup():
    from portfolio_pilot.utils.db import init_db, get_session
    from portfolio_pilot.models import Company
    from portfolio_pilot.utils.db_seed import seed_if_empty
    init_db()
    s = get_session()
    try:
        if s.query(Company).count() == 0:
            seed_if_empty(s)
    finally:
        s.close()

from jinja2 import Environment, FileSystemLoader, select_autoescape

jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


def render(template: str, **kwargs) -> HTMLResponse:
    tmpl = jinja_env.get_template(template)
    return HTMLResponse(tmpl.render(**kwargs))


def _get_company_or_404(slug: str):
    session = get_session()
    try:
        company = session.query(Company).filter_by(slug=slug).first()
        if not company:
            from fastapi import HTTPException
            raise HTTPException(404, "Company not found")
        return company, session
    except:
        session.close()
        raise


# ── Dashboard ──────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def dashboard():
    session = get_session()
    companies = session.query(Company).filter(Company.status == "在管").all()
    current_period = datetime.now().strftime("%Y-%m")

    portfolio_data = []
    missing_snapshots = []
    light_counts = {"red": 0, "yellow": 0, "green": 0, "none": 0}
    tier_counts = {"A": 0, "B": 0, "C": 0, "D": 0}
    risk_counts = {"low_runway": 0, "negative_cf": 0, "low_efficiency": 0}

    # Portfolio-level aggregates
    total_revenue = 0.0
    total_ending_cash = 0.0
    gross_margins = []
    runways = []
    rev_per_heads = []

    # Risk quadrants
    quadrants = {"healthy": [], "cash_rich": [], "efficient_tight": [], "distressed": []}
    runway_buckets = {"red": [], "yellow": [], "green": []}

    for c in companies:
        latest = (
            session.query(MonthlySnapshot)
            .filter(MonthlySnapshot.company_id == c.id, MonthlySnapshot.status == "complete")
            .order_by(MonthlySnapshot.period.desc())
            .first()
        )
        if not latest or latest.period != current_period:
            missing_snapshots.append(c)

        light = c.current_traffic_light or "none"
        light_counts[light] = light_counts.get(light, 0) + 1
        tier = c.management_tier or ""
        if tier in tier_counts:
            tier_counts[tier] += 1

        # Computed indicators
        rd_ratio = None
        if latest and latest.rd_expense is not None and latest.total_opex and latest.total_opex > 0:
            rd_ratio = round(latest.rd_expense / latest.total_opex * 100, 1)

        rev_per_head = None
        if latest and latest.headcount and latest.headcount > 0 and latest.revenue:
            rev_per_head = round(latest.revenue / latest.headcount * 12, 1)  # annualized

        runway = latest.runway_months if latest else None
        ncf = latest.net_cash_flow if latest else None

        if runway is not None and runway < 6:
            risk_counts["low_runway"] += 1
        if ncf is not None and ncf < 0:
            risk_counts["negative_cf"] += 1
        if rev_per_head is not None and rev_per_head < 30:
            risk_counts["low_efficiency"] += 1

        # Portfolio aggregates
        if latest and latest.revenue:
            total_revenue += latest.revenue
        if latest and latest.ending_cash:
            total_ending_cash += latest.ending_cash
        if latest and latest.gross_margin_pct is not None:
            gross_margins.append(latest.gross_margin_pct)
        if runway is not None:
            runways.append(runway)
        if rev_per_head is not None:
            rev_per_heads.append(rev_per_head)

        # Risk quadrant classification
        company_ref = {"name": c.name, "slug": c.slug, "light": light, "runway": runway, "rev_per_head": rev_per_head}
        if runway is not None and rev_per_head is not None:
            if runway >= 12 and rev_per_head >= 50:
                quadrants["healthy"].append(company_ref)
            elif runway >= 12 and rev_per_head < 50:
                quadrants["cash_rich"].append(company_ref)
            elif runway < 12 and rev_per_head >= 50:
                quadrants["efficient_tight"].append(company_ref)
            else:
                quadrants["distressed"].append(company_ref)

        # Runway buckets
        if runway is not None:
            if runway < 6:
                runway_buckets["red"].append(company_ref)
            elif runway < 12:
                runway_buckets["yellow"].append(company_ref)
            else:
                runway_buckets["green"].append(company_ref)

        portfolio_data.append({
            "company": c,
            "latest_snapshot": latest,
            "runway_months": runway,
            "revenue": latest.revenue if latest else None,
            "revenue_growth": latest.revenue_growth_yoy if latest else None,
            "gross_margin": latest.gross_margin_pct if latest else None,
            "ending_cash": latest.ending_cash if latest else None,
            "headcount": latest.headcount if latest else None,
            "net_cash_flow": ncf,
            "total_opex": latest.total_opex if latest else None,
            "rd_ratio": rd_ratio,
            "rev_per_head": rev_per_head,
        })

    portfolio_aggregates = {
        "total_monthly_revenue": round(total_revenue, 1),
        "total_ending_cash": round(total_ending_cash, 1),
        "avg_gross_margin": round(sum(gross_margins) / len(gross_margins), 1) if gross_margins else None,
        "avg_runway": round(sum(runways) / len(runways), 1) if runways else None,
        "avg_rev_per_head": round(sum(rev_per_heads) / len(rev_per_heads), 1) if rev_per_heads else None,
        "companies_with_data": len([p for p in portfolio_data if p["latest_snapshot"]]),
    }

    # Per-company data gaps for the data health alert section
    critical_snapshot_fields = [
        ("revenue", "营收"), ("gross_margin_pct", "毛利率"), ("ending_cash", "期末现金"),
        ("runway_months", "现金跑道"), ("headcount", "员工人数"), ("rd_expense", "研发费用"),
        ("accounts_receivable", "应收账款"),
    ]
    data_gaps = []
    for p in portfolio_data:
        c = p["company"]
        latest = p["latest_snapshot"]
        gaps = []

        # Gap 1: Missing current month
        if c not in [ms for ms in missing_snapshots]:
            pass  # has current month
        else:
            gaps.append({"level": "critical", "detail": f"本月({current_period})未填报月报"})

        # Gap 2: Incomplete critical fields in latest snapshot
        if latest:
            missing_fields = []
            for field, label in critical_snapshot_fields:
                if getattr(latest, field, None) is None:
                    missing_fields.append(label)
            if missing_fields:
                gaps.append({"level": "warning", "detail": f"最新月报({latest.period})缺: {', '.join(missing_fields)}"})
        else:
            gaps.append({"level": "critical", "detail": "无任何月报记录"})

        # Gap 3: No operational metrics
        om_count = (
            session.query(OperationalMetrics)
            .filter_by(company_id=c.id)
            .count()
        )
        if om_count == 0:
            gaps.append({"level": "info", "detail": "无运营指标（第二层）"})

        # Gap 4: No fundraising rounds
        fr_count = (
            session.query(FundraisingRound)
            .filter_by(company_id=c.id)
            .count()
        )
        if fr_count == 0:
            gaps.append({"level": "info", "detail": "无融资历程记录"})

        # Gap 5: Incomplete company profile
        profile_gaps = []
        if not c.sector or c.sector == "其他":
            profile_gaps.append("赛道")
        if not c.stage:
            profile_gaps.append("阶段")
        if not c.description:
            profile_gaps.append("公司简介")
        if not c.investment_amount:
            profile_gaps.append("投资金额")
        if not c.equity_pct:
            profile_gaps.append("持股比例")
        if c.investment_date is None:
            profile_gaps.append("投资日期")
        if profile_gaps:
            gaps.append({"level": "info", "detail": f"档案缺: {', '.join(profile_gaps)}"})

        if gaps:
            critical_count = sum(1 for g in gaps if g["level"] == "critical")
            warning_count = sum(1 for g in gaps if g["level"] == "warning")
            data_gaps.append({
                "company": c,
                "gaps": gaps,
                "critical_count": critical_count,
                "warning_count": warning_count,
            })

    # Sort: critical first, then by total gap count
    data_gaps.sort(key=lambda x: (x["critical_count"], x["warning_count"], len(x["gaps"])), reverse=True)

    active_alerts = (
        session.query(Alert)
        .options(joinedload(Alert.company))
        .filter(Alert.is_active == True)
        .order_by(Alert.created_at.desc())
        .limit(10)
        .all()
    )

    session.close()

    return render(
        "dashboard.html",
        portfolio=portfolio_data,
        light_counts=light_counts,
        tier_counts=tier_counts,
        risk_counts=risk_counts,
        portfolio_aggregates=portfolio_aggregates,
        quadrants=quadrants,
        runway_buckets=runway_buckets,
        data_gaps=data_gaps,
        active_alerts=active_alerts,
        missing_snapshots=missing_snapshots,
        current_period=current_period,
    )


# ── Companies ──────────────────────────────────────────

@app.get("/companies", response_class=HTMLResponse)
def list_companies():
    session = get_session()
    companies = session.query(Company).order_by(Company.name).all()
    session.close()
    return render("companies/list.html", companies=companies)


@app.get("/companies/add", response_class=HTMLResponse)
def add_company_form():
    from portfolio_pilot.models.company import SECTORS, STAGES
    return render("companies/add.html", sectors=SECTORS, stages=STAGES)


@app.post("/companies/add", response_class=HTMLResponse)
def add_company(
    name: str = Form(...),
    sector: str = Form(...),
    stage: str = Form(...),
    description: str = Form(""),
    founded_year: int = Form(None),
    city: str = Form(""),
    investment_round: str = Form(""),
    investment_amount: float = Form(None),
    post_money_valuation: float = Form(None),
    equity_pct: float = Form(None),
    investment_date: str = Form(""),
    board_seat: bool = Form(False),
):
    session = get_session()

    slug = name.strip().lower().replace(" ", "-").replace("（", "-").replace("）", "").replace("(", "-").replace(")", "")

    company = Company(
        name=name.strip(),
        slug=slug,
        sector=sector,
        stage=stage,
        description=description,
        founded_year=founded_year if founded_year else None,
        city=city.strip() if city else None,
        investment_round=investment_round if investment_round else None,
        investment_amount=investment_amount,
        post_money_valuation=post_money_valuation,
        equity_pct=equity_pct,
        investment_date=datetime.strptime(investment_date, "%Y-%m-%d") if investment_date else None,
        board_seat=board_seat,
    )

    try:
        session.add(company)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        from portfolio_pilot.models.company import SECTORS, STAGES
        return render(
            "companies/add.html",
            sectors=SECTORS,
            stages=STAGES,
            error=f"Failed to add company: {e}",
            values={
                "name": name, "sector": sector, "stage": stage,
                "description": description, "founded_year": founded_year,
                "city": city, "investment_round": investment_round,
                "investment_amount": investment_amount,
                "post_money_valuation": post_money_valuation,
                "equity_pct": equity_pct, "investment_date": investment_date,
            },
        )


@app.get("/companies/{slug}", response_class=HTMLResponse)
def company_detail(slug: str):
    company, session = _get_company_or_404(slug)

    snapshots = (
        session.query(MonthlySnapshot)
        .filter_by(company_id=company.id)
        .order_by(MonthlySnapshot.period.desc())
        .all()
    )

    comm_logs = (
        session.query(CommunicationLog)
        .filter_by(company_id=company.id)
        .order_by(CommunicationLog.date.desc())
        .limit(10)
        .all()
    )

    fundraising = (
        session.query(FundraisingRound)
        .filter_by(company_id=company.id)
        .order_by(FundraisingRound.round_date)
        .all()
    )

    docs = (
        session.query(Document)
        .filter_by(company_id=company.id)
        .order_by(Document.created_at.desc())
        .all()
    )

    op_metrics = (
        session.query(OperationalMetrics)
        .filter_by(company_id=company.id)
        .order_by(OperationalMetrics.period.desc())
        .limit(4)
        .all()
    )

    alerts = (
        session.query(Alert)
        .options(joinedload(Alert.company))
        .filter_by(company_id=company.id, is_active=True)
        .order_by(Alert.created_at.desc())
        .all()
    )

    # Chart data for history
    periods = [s.period for s in reversed(snapshots[-12:])]
    revenues = [s.revenue or 0 for s in reversed(snapshots[-12:])]
    ending_cash = [s.ending_cash or 0 for s in reversed(snapshots[-12:])]
    net_cash_flows = [s.net_cash_flow or 0 for s in reversed(snapshots[-12:])]
    runways = [s.runway_months or 0 for s in reversed(snapshots[-12:])]

    # Compute financial indicators
    from portfolio_pilot.indicators import compute_indicators
    indicators = compute_indicators(snapshots)

    # Group snapshots by year with aggregates for collapsible display
    from collections import OrderedDict
    year_groups = OrderedDict()
    for s in snapshots:
        year = s.period[:4]  # "2025-12" -> "2025"
        if year not in year_groups:
            year_groups[year] = []
        year_groups[year].append(s)
    snapshot_years = []
    for y, months in year_groups.items():
        # Year-level aggregates
        revs = [m.revenue for m in months if m.revenue]
        gms = [m.gross_margin_pct for m in months if m.gross_margin_pct is not None]
        runways_vals = [m.runway_months for m in months if m.runway_months is not None]
        ncf_vals = [m.net_cash_flow for m in months if m.net_cash_flow is not None]
        ending_cash_val = months[0].ending_cash if months else None  # latest month
        headcount_val = months[0].headcount if months else None
        snapshot_years.append({
            "year": y,
            "months": months,
            "total_revenue": round(sum(revs), 1) if revs else None,
            "avg_monthly_revenue": round(sum(revs) / len(revs), 1) if revs else None,
            "avg_gross_margin": round(sum(gms) / len(gms), 1) if gms else None,
            "avg_runway": round(sum(runways_vals) / len(runways_vals), 1) if runways_vals else None,
            "ending_cash": ending_cash_val,
            "headcount": headcount_val,
            "net_cash_flow_total": round(sum(ncf_vals), 1) if ncf_vals else None,
            "month_count": len(months),
        })

    session.close()

    return render(
        "companies/detail.html",
        company=company,
        snapshots=snapshots,
        snapshot_years=snapshot_years,
        comm_logs=comm_logs,
        documents=docs,
        alerts=alerts,
        fundraising_rounds=fundraising,
        indicators=indicators,
        op_metrics=op_metrics,
        chart_periods=periods,
        chart_revenues=revenues,
        chart_cash=ending_cash,
        chart_cash_flows=net_cash_flows,
        chart_runways=runways,
    )


# ── Company Edit / Delete ──────────────────────────────

@app.get("/companies/{slug}/edit", response_class=HTMLResponse)
def edit_company_form(slug: str):
    company, session = _get_company_or_404(slug)
    from portfolio_pilot.models.company import SECTORS, STAGES
    session.close()
    return render("companies/add.html", sectors=SECTORS, stages=STAGES, company=company, is_edit=True)


@app.post("/companies/{slug}/edit", response_class=HTMLResponse)
def edit_company(
    slug: str,
    name: str = Form(...),
    sector: str = Form(...),
    stage: str = Form(...),
    description: str = Form(""),
    founded_year: int = Form(None),
    city: str = Form(""),
    investment_round: str = Form(""),
    investment_amount: float = Form(None),
    post_money_valuation: float = Form(None),
    equity_pct: float = Form(None),
    investment_date: str = Form(""),
    board_seat: bool = Form(False),
):
    company, session = _get_company_or_404(slug)

    new_slug = name.strip().lower().replace(" ", "-").replace("（", "-").replace("）", "").replace("(", "-").replace(")", "")

    company.name = name.strip()
    company.slug = new_slug
    company.sector = sector
    company.stage = stage
    company.description = description or None
    company.founded_year = founded_year if founded_year else None
    company.city = city.strip() if city else None
    company.investment_round = investment_round if investment_round else None
    company.investment_amount = investment_amount
    company.post_money_valuation = post_money_valuation
    company.equity_pct = equity_pct
    company.investment_date = datetime.strptime(investment_date, "%Y-%m-%d") if investment_date else None
    company.board_seat = board_seat

    try:
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{new_slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.expunge(company)  # detach so template can read attrs after session close
        session.close()
        from portfolio_pilot.models.company import SECTORS, STAGES
        return render("companies/add.html", sectors=SECTORS, stages=STAGES, company=company, is_edit=True, error=f"保存失败：{e}")


@app.post("/companies/{slug}/delete", response_class=HTMLResponse)
def delete_company(slug: str):
    company, session = _get_company_or_404(slug)
    try:
        session.delete(company)
        session.commit()
        session.close()
        return RedirectResponse("/companies", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return HTMLResponse(f"<div class='error-banner'>删除失败：{e}</div>", status_code=400)


# ── Snapshots ──────────────────────────────────────────

@app.get("/companies/{slug}/snapshots/add", response_class=HTMLResponse)
def add_snapshot_form(slug: str):
    company, session = _get_company_or_404(slug)
    session.close()
    from datetime import datetime
    current_period = datetime.now().strftime("%Y-%m")
    return render("snapshots/add.html", company=company, current_period=current_period)


@app.post("/companies/{slug}/snapshots/add", response_class=HTMLResponse)
def add_snapshot(
    slug: str,
    period: str = Form(...),
    revenue: float = Form(None),
    cogs: float = Form(None),
    gross_margin_pct: float = Form(None),
    revenue_growth_yoy: float = Form(None),
    revenue_growth_mom: float = Form(None),
    rd_expense: float = Form(None),
    sales_mgmt_expense: float = Form(None),
    total_opex: float = Form(None),
    accounts_receivable: float = Form(None),
    beginning_cash: float = Form(None),
    ending_cash: float = Form(None),
    net_cash_flow: float = Form(None),
    runway_months: float = Form(None),
    headcount: int = Form(None),
    headcount_change: int = Form(0),
    key_events: str = Form(""),
    founder_sentiment: str = Form("neutral"),
    asks: str = Form(""),
    highlights: str = Form(""),
    lowlights: str = Form(""),
):
    company, session = _get_company_or_404(slug)

    snap = MonthlySnapshot(
        company_id=company.id,
        period=period,
        revenue=revenue,
        cogs=cogs,
        gross_margin_pct=gross_margin_pct if gross_margin_pct else None,
        revenue_growth_yoy=revenue_growth_yoy,
        revenue_growth_mom=revenue_growth_mom,
        rd_expense=rd_expense,
        sales_mgmt_expense=sales_mgmt_expense,
        total_opex=total_opex if total_opex else None,
        accounts_receivable=accounts_receivable,
        beginning_cash=beginning_cash,
        ending_cash=ending_cash,
        net_cash_flow=net_cash_flow if net_cash_flow else None,
        runway_months=int(runway_months) if runway_months else None,
        headcount=headcount,
        headcount_change=headcount_change,
        key_events=key_events.strip() if key_events else None,
        founder_sentiment=founder_sentiment,
        asks=asks.strip() if asks else None,
        highlights=highlights.strip() if highlights else None,
        lowlights=lowlights.strip() if lowlights else None,
        status="complete",
    )

    try:
        session.add(snap)
        session.commit()
        # Run alert rules after new snapshot
        from portfolio_pilot.alert_rules import run_rules_for_company
        run_rules_for_company(session, company.id)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return render(
            "snapshots/add.html",
            company=company,
            current_period=period,
            error=str(e),
        )


# ── Snapshot Edit / Delete ─────────────────────────────

@app.get("/companies/{slug}/snapshots/{snapshot_id}/edit", response_class=HTMLResponse)
def edit_snapshot_form(slug: str, snapshot_id: str):
    company, session = _get_company_or_404(slug)
    snap = session.query(MonthlySnapshot).filter_by(id=snapshot_id, company_id=company.id).first()
    if not snap:
        session.close()
        return HTMLResponse("Snapshot not found", status_code=404)
    session.close()
    return render("snapshots/add.html", company=company, snapshot=snap, is_edit=True)


@app.post("/companies/{slug}/snapshots/{snapshot_id}/edit", response_class=HTMLResponse)
def edit_snapshot(
    slug: str,
    snapshot_id: str,
    period: str = Form(...),
    revenue: float = Form(None),
    cogs: float = Form(None),
    gross_margin_pct: float = Form(None),
    revenue_growth_yoy: float = Form(None),
    revenue_growth_mom: float = Form(None),
    rd_expense: float = Form(None),
    sales_mgmt_expense: float = Form(None),
    total_opex: float = Form(None),
    accounts_receivable: float = Form(None),
    beginning_cash: float = Form(None),
    ending_cash: float = Form(None),
    net_cash_flow: float = Form(None),
    runway_months: float = Form(None),
    headcount: int = Form(None),
    headcount_change: int = Form(0),
    key_events: str = Form(""),
    founder_sentiment: str = Form("neutral"),
    asks: str = Form(""),
    highlights: str = Form(""),
    lowlights: str = Form(""),
):
    company, session = _get_company_or_404(slug)
    snap = session.query(MonthlySnapshot).filter_by(id=snapshot_id, company_id=company.id).first()
    if not snap:
        session.close()
        return HTMLResponse("Snapshot not found", status_code=404)

    snap.period = period
    snap.revenue = revenue
    snap.cogs = cogs
    snap.gross_margin_pct = gross_margin_pct if gross_margin_pct else None
    snap.revenue_growth_yoy = revenue_growth_yoy
    snap.revenue_growth_mom = revenue_growth_mom
    snap.rd_expense = rd_expense
    snap.sales_mgmt_expense = sales_mgmt_expense
    snap.total_opex = total_opex if total_opex else None
    snap.accounts_receivable = accounts_receivable
    snap.beginning_cash = beginning_cash
    snap.ending_cash = ending_cash
    snap.net_cash_flow = net_cash_flow if net_cash_flow else None
    snap.runway_months = int(runway_months) if runway_months else None
    snap.headcount = headcount
    snap.headcount_change = headcount_change
    snap.key_events = key_events.strip() if key_events else None
    snap.founder_sentiment = founder_sentiment
    snap.asks = asks.strip() if asks else None
    snap.highlights = highlights.strip() if highlights else None
    snap.lowlights = lowlights.strip() if lowlights else None

    try:
        session.commit()
        from portfolio_pilot.alert_rules import run_rules_for_company
        run_rules_for_company(session, company.id)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return render("snapshots/add.html", company=company, snapshot=snap, is_edit=True, error=str(e))


@app.post("/companies/{slug}/snapshots/{snapshot_id}/delete", response_class=HTMLResponse)
def delete_snapshot(slug: str, snapshot_id: str):
    company, session = _get_company_or_404(slug)
    snap = session.query(MonthlySnapshot).filter_by(id=snapshot_id, company_id=company.id).first()
    if not snap:
        session.close()
        return HTMLResponse("Snapshot not found", status_code=404)

    try:
        session.delete(snap)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return HTMLResponse(f"<div class='error-banner'>删除失败：{e}</div>", status_code=400)


# ── Fundraising ────────────────────────────────────────

@app.post("/companies/{slug}/fundraising/add", response_class=HTMLResponse)
def add_fundraising_round(
    slug: str,
    round_name: str = Form(...),
    round_date: str = Form(""),
    total_amount: float = Form(None),
    pre_money_valuation: float = Form(None),
    post_money_valuation: float = Form(None),
    our_participation: bool = Form(False),
    our_investment: float = Form(None),
    equity_pct: float = Form(None),
    lead_investor: str = Form(""),
    co_investors: str = Form(""),
    board_seat: bool = Form(False),
    notes: str = Form(""),
):
    company, session = _get_company_or_404(slug)

    fr = FundraisingRound(
        company_id=company.id,
        round_name=round_name,
        round_date=datetime.strptime(round_date, "%Y-%m-%d") if round_date else None,
        total_amount=total_amount,
        pre_money_valuation=pre_money_valuation,
        post_money_valuation=post_money_valuation,
        our_participation=our_participation,
        our_investment=our_investment,
        equity_pct=equity_pct,
        lead_investor=lead_investor.strip() if lead_investor else None,
        co_investors=co_investors.strip() if co_investors else None,
        board_seat=board_seat,
        notes=notes.strip() if notes else None,
    )

    try:
        session.add(fr)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return HTMLResponse(f"<div class='error-banner'>添加失败：{e}</div>", status_code=400)


# ── Communication Logs ─────────────────────────────────

@app.get("/companies/{slug}/comm-logs/add", response_class=HTMLResponse)
def add_comm_log_form(slug: str):
    company, session = _get_company_or_404(slug)
    session.close()
    return render("comm_logs/add.html", company=company)


@app.post("/companies/{slug}/comm-logs/add", response_class=HTMLResponse)
def add_comm_log(
    slug: str,
    date: str = Form(...),
    channel: str = Form(...),
    summary: str = Form(""),
    follow_up_date: str = Form(""),
    action_items: str = Form(""),
):
    company, session = _get_company_or_404(slug)

    items = None
    if action_items.strip():
        try:
            items = [line.strip() for line in action_items.strip().split("\n") if line.strip()]
        except Exception:
            items = [action_items.strip()]

    log = CommunicationLog(
        company_id=company.id,
        date=datetime.strptime(date, "%Y-%m-%d") if date else datetime.now(),
        channel=channel,
        summary=summary.strip() if summary else None,
        follow_up_date=datetime.strptime(follow_up_date, "%Y-%m-%d").date() if follow_up_date else None,
        action_items=items,
    )

    try:
        session.add(log)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return render("comm_logs/add.html", company=company, error=f"添加失败：{e}", values={
            "date": date, "channel": channel, "summary": summary,
            "follow_up_date": follow_up_date, "action_items": action_items,
        })


@app.get("/companies/{slug}/comm-logs/{log_id}/edit", response_class=HTMLResponse)
def edit_comm_log_form(slug: str, log_id: str):
    company, session = _get_company_or_404(slug)
    log = session.query(CommunicationLog).filter_by(id=log_id, company_id=company.id).first()
    if not log:
        session.close()
        return HTMLResponse("Not found", status_code=404)
    session.close()
    return render("comm_logs/add.html", company=company, log=log, is_edit=True)


@app.post("/companies/{slug}/comm-logs/{log_id}/edit", response_class=HTMLResponse)
def edit_comm_log(
    slug: str,
    log_id: str,
    date: str = Form(...),
    channel: str = Form(...),
    summary: str = Form(""),
    follow_up_date: str = Form(""),
    action_items: str = Form(""),
    follow_up_done: bool = Form(False),
):
    company, session = _get_company_or_404(slug)
    log = session.query(CommunicationLog).filter_by(id=log_id, company_id=company.id).first()
    if not log:
        session.close()
        return HTMLResponse("Not found", status_code=404)

    items = None
    if action_items.strip():
        try:
            items = [line.strip() for line in action_items.strip().split("\n") if line.strip()]
        except Exception:
            items = [action_items.strip()]

    log.date = datetime.strptime(date, "%Y-%m-%d") if date else log.date
    log.channel = channel
    log.summary = summary.strip() if summary else None
    log.follow_up_date = datetime.strptime(follow_up_date, "%Y-%m-%d").date() if follow_up_date else None
    log.action_items = items
    log.follow_up_done = follow_up_done

    try:
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return render("comm_logs/add.html", company=company, log=log, is_edit=True, error=f"保存失败：{e}")


@app.post("/companies/{slug}/comm-logs/{log_id}/delete", response_class=HTMLResponse)
def delete_comm_log(slug: str, log_id: str):
    company, session = _get_company_or_404(slug)
    log = session.query(CommunicationLog).filter_by(id=log_id, company_id=company.id).first()
    if not log:
        session.close()
        return HTMLResponse("Not found", status_code=404)
    try:
        session.delete(log)
        session.commit()
        session.close()
        return RedirectResponse(f"/companies/{slug}", status_code=303)
    except Exception as e:
        session.rollback()
        session.close()
        return HTMLResponse(f"<div class='error-banner'>删除失败：{e}</div>", status_code=400)


# ── Alerts ─────────────────────────────────────────────

@app.get("/alerts", response_class=HTMLResponse)
def list_alerts():
    session = get_session()
    alerts = (
        session.query(Alert)
        .options(joinedload(Alert.company))
        .filter(Alert.is_active == True)
        .order_by(Alert.created_at.desc())
        .all()
    )
    session.close()
    return render("alerts.html", alerts=alerts)


@app.get("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: str):
    session = get_session()
    alert = session.query(Alert).filter_by(id=alert_id).first()
    if alert:
        alert.is_acknowledged = True
        session.commit()
    session.close()
    return RedirectResponse("/", status_code=303)


@app.get("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: str):
    session = get_session()
    alert = session.query(Alert).filter_by(id=alert_id).first()
    if alert:
        alert.is_active = False
        alert.resolved_at = datetime.now(timezone.utc)
        session.commit()
    session.close()
    return RedirectResponse("/", status_code=303)


# ── Upload helpers ──────────────────────────────────────

def _build_tables_text(parsed) -> str:
    """Convert parsed tables to markdown for AI analysis."""
    parts = []
    for ti, table in enumerate(parsed.tables):
        if not table:
            continue
        rows, cols = len(table), len(table[0]) if table else 0
        parts.append(f"\n### Table {ti+1} ({rows}行×{cols}列)\n")
        for ri, row in enumerate(table):
            cleaned = [cell.strip().replace("\n", " ") for cell in row]
            parts.append("| " + " | ".join(cleaned) + " |\n")
            if ri == 0:
                parts.append("| " + " | ".join(["---"] * len(row)) + " |\n")
    return "".join(parts)


def _serialize_companies(companies: list) -> list[dict]:
    """Convert extracted companies to JSON-safe dicts."""
    fields = [
        "name", "slug_hint", "sector", "stage", "description", "founded_year",
        "city", "traffic_light", "confidence", "investment_round", "investment_amount",
        "post_money_valuation", "equity_pct", "investment_date", "lead_investor",
        "annual_revenue", "annual_revenue_growth", "annual_net_profit", "gross_margin_pct",
        "ending_cash", "accounts_receivable", "headcount",
        "fundraising_rounds", "monthly_snapshots", "alerts", "operational_metrics",
    ]
    return [{f: getattr(c, f, None) for f in fields} for c in companies]


# ── Upload & AI Analysis ────────────────────────────────

@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    return render("upload.html", request=request)


@app.post("/upload/analyze")
async def upload_analyze(file: UploadFile = File(...)):
    """Parse uploaded file, archive, then run AI analysis in background. Returns doc_id for polling."""
    ext = PathLib(file.filename or "").suffix.lower()
    if ext not in (".docx", ".pdf", ".xlsx", ".xls"):
        return JSONResponse({"success": False, "error": f"不支持的文件格式: {ext}。支持: .docx .pdf .xlsx .xls"}, status_code=400)

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        parsed = parse_file(tmp_path)

        from portfolio_pilot.utils.config import documents_path
        docs_dir = documents_path()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safe_name = f"{timestamp}_{parsed.filename}"
        archive_path = docs_dir / safe_name
        shutil.copy(tmp_path, str(archive_path))

        session = get_session()
        try:
            doc_record = Document(
                title=parsed.filename,
                doc_type=parsed.file_type,
                file_path=str(archive_path),
                file_size=archive_path.stat().st_size,
                date_received=datetime.now(timezone.utc),
                status="pending",
            )
            session.add(doc_record)
            session.commit()
            doc_id = doc_record.id
        finally:
            session.close()

        # Launch background AI analysis
        full_text = parsed.full_text
        tables_text = _build_tables_text(parsed)
        import asyncio
        asyncio.create_task(_run_analysis_background(doc_id, full_text, tables_text))

        return JSONResponse({
            "success": True,
            "doc_id": doc_id,
            "filename": parsed.filename,
            "file_type": parsed.file_type,
            "paragraph_count": parsed.metadata.get("paragraph_count", 0),
            "table_count": parsed.metadata.get("table_count", 0),
            "status": "pending",
        })

    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        try:
            PathLib(tmp_path).unlink()
        except Exception:
            pass


async def _run_analysis_background(doc_id: str, full_text: str, tables_text: str):
    """Run AI analysis in background, update Document record when done."""
    import asyncio as _asyncio
    loop = _asyncio.get_event_loop()
    from portfolio_pilot.ai.analyzer import analyze_document

    def _run():
        session = get_session()
        try:
            doc = session.query(Document).filter_by(id=doc_id).first()
            if not doc:
                return
            doc.status = "analyzing"
            session.commit()

            result = analyze_document(full_text, tables_text)

            if result.success:
                doc.status = "analyzed"
                doc.ai_summary = json.dumps({
                    "companies": _serialize_companies(result.companies),
                }, ensure_ascii=False)
            else:
                doc.status = "error"
                doc.error_message = result.error
            session.commit()
        except Exception as e:
            try:
                doc = session.query(Document).filter_by(id=doc_id).first()
                if doc:
                    doc.status = "error"
                    doc.error_message = str(e)
                    session.commit()
            except Exception:
                pass
        finally:
            session.close()

    await loop.run_in_executor(None, _run)


@app.get("/upload/status/{doc_id}")
def upload_status(doc_id: str):
    """Poll analysis status. Returns results when complete."""
    session = get_session()
    try:
        doc = session.query(Document).filter_by(id=doc_id).first()
        if not doc:
            return JSONResponse({"success": False, "error": "Document not found"}, status_code=404)

        if doc.status == "analyzed" and doc.ai_summary:
            data = {"success": True, "doc_id": doc_id, "status": "analyzed"}
            data.update(json.loads(doc.ai_summary))
            return JSONResponse(data)

        if doc.status == "error":
            return JSONResponse({
                "success": False, "doc_id": doc_id, "status": "error",
                "error": doc.error_message or "Analysis failed",
            })

        return JSONResponse({"success": True, "doc_id": doc_id, "status": doc.status})
    finally:
        session.close()


@app.post("/upload/confirm")
async def upload_confirm(request: Request):
    """Save confirmed analysis results to database."""
    body = await request.json()
    companies_data = body.get("companies", [])
    doc_id = body.get("doc_id")

    session = get_session()
    imported = {"companies": 0, "snapshots": 0, "rounds": 0, "alerts": 0, "op_metrics": 0}

    try:
        for cd in companies_data:
            if not cd.get("name"):
                continue

            # Generate slug
            slug = cd.get("slug_hint", "").strip().lower().replace(" ", "-")
            if not slug:
                slug = cd["name"].strip().lower().replace(" ", "-")

            # Check if company exists by slug or name
            company = session.query(Company).filter(
                (Company.slug == slug) | (Company.name == cd["name"])
            ).first()

            if company:
                # Update existing company
                if cd.get("description"):
                    company.description = cd["description"]
                if cd.get("traffic_light"):
                    company.current_traffic_light = cd["traffic_light"]
                if cd.get("sector"):
                    company.sector = cd["sector"]
                if cd.get("stage"):
                    company.stage = cd["stage"]
                if cd.get("investment_amount") and not company.investment_amount:
                    company.investment_amount = cd["investment_amount"]
                if cd.get("post_money_valuation") and not company.post_money_valuation:
                    company.post_money_valuation = cd["post_money_valuation"]
                if cd.get("equity_pct") and not company.equity_pct:
                    company.equity_pct = cd["equity_pct"]
            else:
                # Create new company
                company = Company(
                    name=cd["name"],
                    slug=slug,
                    sector=cd.get("sector", "其他"),
                    stage=cd.get("stage", "种子轮"),
                    description=cd.get("description", ""),
                    founded_year=cd.get("founded_year"),
                    city=cd.get("city", ""),
                    status="在管",
                    investment_round=cd.get("investment_round", ""),
                    investment_amount=cd.get("investment_amount"),
                    post_money_valuation=cd.get("post_money_valuation"),
                    equity_pct=cd.get("equity_pct"),
                    investment_date=datetime.strptime(cd["investment_date"], "%Y-%m-%d") if cd.get("investment_date") else None,
                    current_traffic_light=cd.get("traffic_light", "yellow"),
                )
                session.add(company)

            session.flush()
            imported["companies"] += 1

            # Link document to company if doc_id provided
            if doc_id:
                doc = session.query(Document).filter_by(id=doc_id).first()
                if doc and not doc.company_id:
                    doc.company_id = company.id
                    doc.status = "imported"

            # Import fundraising rounds
            for fr in cd.get("fundraising_rounds", []):
                if not fr.get("round_name"):
                    continue
                existing = session.query(FundraisingRound).filter(
                    FundraisingRound.company_id == company.id,
                    FundraisingRound.round_name == fr["round_name"],
                ).first()
                if not existing:
                    session.add(FundraisingRound(
                        company_id=company.id,
                        round_name=fr["round_name"],
                        round_date=datetime.strptime(fr["round_date"], "%Y-%m-%d") if fr.get("round_date") else None,
                        total_amount=fr.get("total_amount"),
                        post_money_valuation=fr.get("post_money_valuation"),
                        our_investment=fr.get("our_investment"),
                        equity_pct=fr.get("equity_pct"),
                        our_participation=True if (fr.get("our_investment") and fr["our_investment"] > 0) else False,
                        lead_investor=fr.get("lead_investor", ""),
                        co_investors=fr.get("co_investors", ""),
                        notes=fr.get("notes", ""),
                    ))
                    imported["rounds"] += 1

            # Import monthly snapshots
            for ms in cd.get("monthly_snapshots", []):
                if not ms.get("period"):
                    continue
                existing = session.query(MonthlySnapshot).filter(
                    MonthlySnapshot.company_id == company.id,
                    MonthlySnapshot.period == ms["period"],
                ).first()
                if not existing:
                    revenue = ms.get("revenue")
                    cogs = ms.get("cogs")
                    gm = None
                    if revenue and cogs and revenue > 0:
                        gm = round((revenue - cogs) / revenue * 100, 1)

                    opex = None
                    rd = ms.get("rd_expense")
                    sm = ms.get("sales_mgmt_expense")
                    if rd is not None or sm is not None:
                        opex = (rd or 0) + (sm or 0)

                    net_cf = None
                    beg = ms.get("beginning_cash")
                    end = ms.get("ending_cash")
                    if beg is not None and end is not None:
                        net_cf = round(end - beg, 2)

                    runway = None
                    if end and net_cf and net_cf < 0:
                        runway = int(end / abs(net_cf))

                    session.add(MonthlySnapshot(
                        company_id=company.id,
                        period=ms["period"],
                        revenue=revenue,
                        cogs=cogs,
                        gross_margin_pct=gm,
                        rd_expense=rd,
                        sales_mgmt_expense=sm,
                        total_opex=opex,
                        accounts_receivable=ms.get("accounts_receivable"),
                        beginning_cash=beg,
                        ending_cash=end,
                        net_cash_flow=net_cf,
                        runway_months=runway,
                        headcount=ms.get("headcount"),
                        key_events=ms.get("key_events", ""),
                        founder_sentiment=ms.get("sentiment", "neutral"),
                        status="complete",
                    ))
                    imported["snapshots"] += 1

            # Import alerts
            for al in cd.get("alerts", []):
                if not al.get("title"):
                    continue
                existing = session.query(Alert).filter(
                    Alert.company_id == company.id,
                    Alert.title == al["title"],
                ).first()
                if not existing:
                    session.add(Alert(
                        company_id=company.id,
                        alert_type=al.get("alert_type", "经营预警"),
                        severity=al.get("severity", "warning"),
                        title=al["title"],
                        description=al.get("description", ""),
                        is_active=True,
                    ))
                    imported["alerts"] += 1

            # Import operational metrics
            for om in cd.get("operational_metrics", []):
                if not om.get("period"):
                    continue
                existing = session.query(OperationalMetrics).filter(
                    OperationalMetrics.company_id == company.id,
                    OperationalMetrics.period == om["period"],
                ).first()
                if not existing:
                    session.add(OperationalMetrics(
                        company_id=company.id,
                        period=om["period"],
                        product_rev_pct=om.get("product_rev_pct"),
                        nre_rev_pct=om.get("nre_rev_pct"),
                        service_rev_pct=om.get("service_rev_pct"),
                        subsidy_rev_pct=om.get("subsidy_rev_pct"),
                        other_rev_pct=om.get("other_rev_pct"),
                        top1_customer_pct=om.get("top1_customer_pct"),
                        top2_customer_pct=om.get("top2_customer_pct"),
                        top3_customer_pct=om.get("top3_customer_pct"),
                        top3_combined_pct=om.get("top3_combined_pct"),
                        contract_backlog=om.get("contract_backlog"),
                        intended_orders=om.get("intended_orders"),
                        backlog_coverage_months=om.get("backlog_coverage_months"),
                        capacity_utilization_pct=om.get("capacity_utilization_pct"),
                        yield_pct=om.get("yield_pct"),
                        on_time_delivery_pct=om.get("on_time_delivery_pct"),
                        has_next_round_plan=om.get("has_next_round_plan"),
                        expected_round_date=om.get("expected_round_date"),
                        target_round_amount=om.get("target_round_amount"),
                        has_lead_investor_hint=om.get("has_lead_investor_hint"),
                        fundraising_progress=om.get("fundraising_progress"),
                        key_concerns=om.get("key_concerns"),
                    ))
                    imported["op_metrics"] += 1

        session.commit()
        return JSONResponse({"success": True, "imported": imported})

    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


# ── AI Summary ──────────────────────────────────────────

@app.post("/companies/{slug}/generate-summary")
def generate_summary(slug: str):
    """Generate an AI monthly management summary for the latest snapshot."""
    from portfolio_pilot.ai.summarizer import generate_summary as gen_summary

    session = get_session()
    try:
        company = session.query(Company).filter_by(slug=slug).first()
        if not company:
            return JSONResponse({"success": False, "error": "Company not found"}, status_code=404)

        # Get recent snapshots (4 periods)
        snapshots = (
            session.query(MonthlySnapshot)
            .filter_by(company_id=company.id, status="complete")
            .order_by(MonthlySnapshot.period.desc())
            .limit(4)
            .all()
        )
        if not snapshots:
            return JSONResponse({"success": False, "error": "No snapshot data available"}, status_code=400)

        # Get latest operational metrics
        op_metrics = (
            session.query(OperationalMetrics)
            .filter_by(company_id=company.id)
            .order_by(OperationalMetrics.period.desc())
            .first()
        )

        # Build snapshot dicts
        snap_dicts = []
        for s in snapshots:
            snap_dicts.append({
                "period": s.period,
                "revenue": s.revenue,
                "cogs": s.cogs,
                "gross_margin_pct": s.gross_margin_pct,
                "rd_expense": s.rd_expense,
                "sales_mgmt_expense": s.sales_mgmt_expense,
                "total_opex": s.total_opex,
                "beginning_cash": s.beginning_cash,
                "ending_cash": s.ending_cash,
                "net_cash_flow": s.net_cash_flow,
                "runway_months": s.runway_months,
                "headcount": s.headcount,
                "accounts_receivable": s.accounts_receivable,
            })

        om_dict = None
        if op_metrics:
            om_dict = {
                "nre_rev_pct": op_metrics.nre_rev_pct,
                "product_rev_pct": op_metrics.product_rev_pct,
                "service_rev_pct": op_metrics.service_rev_pct,
                "subsidy_rev_pct": op_metrics.subsidy_rev_pct,
                "top1_customer_pct": op_metrics.top1_customer_pct,
                "top3_combined_pct": op_metrics.top3_combined_pct,
                "contract_backlog": op_metrics.contract_backlog,
                "yield_pct": op_metrics.yield_pct,
                "capacity_utilization_pct": op_metrics.capacity_utilization_pct,
                "has_next_round_plan": op_metrics.has_next_round_plan,
                "expected_round_date": op_metrics.expected_round_date,
                "target_round_amount": op_metrics.target_round_amount,
                "fundraising_progress": op_metrics.fundraising_progress,
                "key_concerns": op_metrics.key_concerns,
            }

        current_period = snapshots[0].period

        result = gen_summary(
            company_name=company.name,
            sector=company.sector or "",
            stage=company.stage or "",
            current_period=current_period,
            snapshots=snap_dicts,
            op_metrics=om_dict,
        )

        if result.success:
            # Save to the latest snapshot
            latest = snapshots[0]
            latest.ai_analysis = result.analysis
            latest.ai_light = result.traffic_light
            if result.risks:
                latest.ai_risks = "\n".join(f"- {r}" for r in result.risks)
            session.commit()

        return JSONResponse({
            "success": result.success,
            "analysis": result.analysis,
            "traffic_light": result.traffic_light,
            "risks": result.risks,
            "error": result.error,
        })

    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


@app.get("/upload/history", response_class=HTMLResponse)
def upload_history(request: Request):
    """Show upload history with analysis results."""
    session = get_session()
    docs = (
        session.query(Document)
        .options(joinedload(Document.company))
        .order_by(Document.created_at.desc())
        .limit(50)
        .all()
    )
    session.close()
    return render("upload_history.html", request=request, docs=docs)


@app.post("/upload/reanalyze/{doc_id}")
async def upload_reanalyze(doc_id: str):
    """Re-run AI analysis on an already-archived document."""
    from portfolio_pilot.ai.analyzer import analyze_document

    session = get_session()
    try:
        doc = session.query(Document).filter_by(id=doc_id).first()
        if not doc or not doc.file_path:
            return JSONResponse({"success": False, "error": "Document not found on disk"}, status_code=404)
        file_path = doc.file_path
    finally:
        session.close()

    try:
        parsed = parse_file(file_path)
        result = analyze_document(parsed.full_text, _build_tables_text(parsed))

        if not result.success:
            return JSONResponse({"success": False, "error": result.error, "raw": result.raw_response})

        return JSONResponse({
            "success": True, "doc_id": doc_id, "filename": parsed.filename,
            "file_type": parsed.file_type,
            "paragraph_count": parsed.metadata.get("paragraph_count", 0),
            "table_count": parsed.metadata.get("table_count", 0),
            "companies": _serialize_companies(result.companies),
        })

    except Exception as e:
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)


@app.get("/upload/download/{doc_id}")
def download_document(doc_id: str):
    """Download an archived document by its ID."""
    from fastapi.responses import FileResponse
    from fastapi import HTTPException

    session = get_session()
    try:
        doc = session.query(Document).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(404, "Document not found")
        file_path = doc.file_path
        if not file_path or not Path(file_path).exists():
            raise HTTPException(404, "File not found on disk")
        media_types = {
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "pdf": "application/pdf",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xls": "application/vnd.ms-excel",
        }
        media_type = media_types.get(doc.doc_type, "application/octet-stream")
        return FileResponse(file_path, media_type=media_type, filename=doc.title)
    finally:
        session.close()


# ── Alert Rules Engine ──────────────────────────────────

@app.post("/companies/{slug}/run-alert-rules")
def run_alert_rules_single(slug: str):
    """Run alert rules on a single company."""
    from portfolio_pilot.alert_rules import run_rules_for_company

    session = get_session()
    try:
        company = session.query(Company).filter_by(slug=slug).first()
        if not company:
            return JSONResponse({"success": False, "error": "Company not found"}, status_code=404)
        new_alerts = run_rules_for_company(session, company.id)
        session.commit()
        return JSONResponse({
            "success": True,
            "alerts_created": len(new_alerts),
            "alerts": [{"title": a.title, "severity": a.severity, "alert_type": a.alert_type} for a in new_alerts],
        })
    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


@app.post("/run-all-alert-rules")
def run_alert_rules_all():
    """Run alert rules on all portfolio companies."""
    from portfolio_pilot.alert_rules import run_rules_for_company

    session = get_session()
    try:
        companies = session.query(Company).filter(Company.status == "在管").all()
        total = 0
        for c in companies:
            new_alerts = run_rules_for_company(session, c.id)
            total += len(new_alerts)
        session.commit()
        return JSONResponse({
            "success": True,
            "companies_checked": len(companies),
            "alerts_created": total,
        })
    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


# ── Management Tier Classification ──────────────────────

@app.post("/companies/{slug}/set-tier")
def set_management_tier(slug: str, tier: str = Form(...), reason: str = Form("")):
    """Manually set the management tier for a company."""
    session = get_session()
    try:
        company = session.query(Company).filter_by(slug=slug).first()
        if not company:
            return JSONResponse({"success": False, "error": "Company not found"}, status_code=404)
        if tier not in ("A", "B", "C", "D"):
            return JSONResponse({"success": False, "error": "Invalid tier. Must be A/B/C/D"}, status_code=400)
        company.management_tier = tier
        company.management_tier_reason = reason.strip() if reason else f"人工设置为{tier}级"
        session.commit()
        return JSONResponse({"success": True, "tier": tier})
    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


@app.post("/suggest-all-tiers")
def suggest_all_tiers():
    """Run tier suggestion on all portfolio companies, set tier where not manually overridden."""
    from portfolio_pilot.tier_suggester import suggest_tier

    session = get_session()
    try:
        companies = session.query(Company).filter(Company.status == "在管").all()
        results = []
        for c in companies:
            snapshots = (
                session.query(MonthlySnapshot)
                .filter_by(company_id=c.id, status="complete")
                .order_by(MonthlySnapshot.period.desc())
                .limit(12)
                .all()
            )
            opm = (
                session.query(OperationalMetrics)
                .filter_by(company_id=c.id)
                .order_by(OperationalMetrics.period.desc())
                .first()
            )
            opm_dict = None
            if opm:
                opm_dict = {
                    "nre_rev_pct": opm.nre_rev_pct,
                    "product_rev_pct": opm.product_rev_pct,
                    "top3_combined_pct": opm.top3_combined_pct,
                    "has_next_round_plan": opm.has_next_round_plan,
                }
            attrs = {
                "stage": c.stage,
                "equity_pct": c.equity_pct,
                "board_seat": c.board_seat,
                "investment_amount": c.investment_amount,
            }
            suggestion = suggest_tier(snapshots, opm_dict, attrs)

            # Set tier: always update if auto-confidence; keep if manually set with higher confidence
            c.management_tier = suggestion.tier
            c.management_tier_reason = "; ".join(suggestion.reasons)

            results.append({
                "slug": c.slug,
                "name": c.name,
                "tier": suggestion.tier,
                "confidence": suggestion.confidence,
                "reasons": suggestion.reasons,
                "risks": suggestion.risk_signals,
            })
        session.commit()
        return JSONResponse({"success": True, "results": results})
    except Exception as e:
        session.rollback()
        return JSONResponse({"success": False, "error": str(e)}, status_code=500)
    finally:
        session.close()


# ── Server entry ───────────────────────────────────────

def run_server(host: str = "127.0.0.1", port: int = 8420):
    uvicorn.run(app, host=host, port=port)
