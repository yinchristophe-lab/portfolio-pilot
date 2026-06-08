"""Portfolio Pilot CLI."""

import typer
from rich.console import Console

app = typer.Typer(
    name="pp",
    help="Portfolio Pilot — AI-powered post-investment management copilot",
    no_args_is_help=True,
)
console = Console()


@app.command()
def setup():
    """Initialize Portfolio Pilot: create database and data directories."""
    from portfolio_pilot.utils.db import init_db
    from portfolio_pilot.utils.config import (
        documents_path,
        reports_path,
        backups_path,
        chroma_path,
        db_path,
    )

    console.print("[bold]Portfolio Pilot Setup[/bold]\n")

    paths = {
        "Database": db_path(),
        "Documents": documents_path(),
        "Reports": reports_path(),
        "Backups": backups_path(),
        "ChromaDB": chroma_path(),
    }

    for label, path in paths.items():
        console.print(f"  {label:12s} {path}")

    init_db()
    console.print("\n  [green]Database initialized.[/green]")
    console.print("\n[bold green]Setup complete.[/bold green]")


@app.command()
def dashboard():
    """Show portfolio overview with traffic lights and key metrics."""
    from portfolio_pilot.utils.db import get_session
    from portfolio_pilot.models import Company, MonthlySnapshot
    from sqlalchemy import desc

    session = get_session()
    companies = session.query(Company).filter(Company.status == "在管").all()

    if not companies:
        console.print("[dim]No companies yet. Use [bold]pp company add[/bold] to get started.[/dim]")
        session.close()
        return

    from rich.table import Table
    table = Table(title="Portfolio Dashboard")
    table.add_column("Company", style="bold")
    table.add_column("Stage")
    table.add_column("Traffic")
    table.add_column("Runway")
    table.add_column("Rev Growth")
    table.add_column("Gross Mgn")
    table.add_column("Cash (万)")
    table.add_column("Net Flow")

    light_styles = {"red": "🔴", "yellow": "🟡", "green": "🟢"}

    for c in companies:
        latest = (
            session.query(MonthlySnapshot)
            .filter(MonthlySnapshot.company_id == c.id, MonthlySnapshot.status == "complete")
            .order_by(desc(MonthlySnapshot.period))
            .first()
        )

        light = light_styles.get(c.current_traffic_light, "⚪") if c.current_traffic_light else "⚪"
        runway = f"{latest.runway_months}m" if latest and latest.runway_months else "-"
        growth = f"{latest.revenue_growth_yoy:.0f}%" if latest and latest.revenue_growth_yoy else "-"
        margin = f"{latest.gross_margin_pct:.0f}%" if latest and latest.gross_margin_pct else "-"
        cash = f"{latest.ending_cash:.0f}" if latest and latest.ending_cash else "-"
        net = f"{latest.net_cash_flow:+.0f}" if latest and latest.net_cash_flow is not None else "-"

        table.add_row(c.name, c.stage, light, runway, growth, margin, cash, net)

    session.close()
    console.print(table)


@app.command()
def serve(host: str = "0.0.0.0", port: int = 8420):
    """Start Portfolio Pilot web server."""
    from portfolio_pilot.web.app import run_server
    import socket
    local_ip = socket.gethostbyname(socket.gethostname())
    console.print(f"[bold]Portfolio Pilot[/bold] running at:")
    console.print(f"  本地:     [link]http://127.0.0.1:{port}[/link]")
    console.print(f"  局域网:   [link]http://{local_ip}:{port}[/link]")
    console.print(f"\n[dim]其他设备在浏览器输入局域网地址即可访问。[/dim]")
    run_server(host=host, port=port)


if __name__ == "__main__":
    app()
