"""Configuration loader — YAML defaults + .env overrides."""

import os
from pathlib import Path

import yaml
from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"


def _load_yaml() -> dict:
    path = CONFIG_DIR / "default.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


_cfg = _load_yaml()


def get(key: str, default=None):
    """Dot-path access: get('alerts.thresholds.runway_red')."""
    parts = key.split(".")
    val = _cfg
    for p in parts:
        if isinstance(val, dict):
            val = val.get(p)
        else:
            return default
        if val is None:
            return default
    return val


def db_path() -> Path:
    path = get("database.path", "data/portfolio.db")
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def chroma_path() -> Path:
    path = get("chroma.path", "data/chroma")
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def documents_path() -> Path:
    path = get("documents.path", "data/documents")
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def reports_path() -> Path:
    path = get("reports.path", "data/reports")
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def backups_path() -> Path:
    path = get("backups.path", "data/backups")
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    model: str = "deepseek-v4-pro"
    max_tokens: int = 4096
    temperature: float = 0.3


class AlertThresholds(BaseModel):
    runway_red: int = 6
    runway_yellow: int = 12
    revenue_growth_yellow: float = 20.0
    revenue_growth_red: float = 0.0
    gross_margin_red: float = 20.0
    headcount_churn_red: float = 20.0


def get_llm_config() -> LLMConfig:
    return LLMConfig(
        provider=get("llm.provider", "deepseek"),
        model=get("llm.model", "deepseek-v4-pro"),
        max_tokens=get("llm.max_tokens", 4096),
        temperature=get("llm.temperature", 0.3),
    )


def get_alert_thresholds() -> AlertThresholds:
    return AlertThresholds(
        runway_red=get("alerts.thresholds.runway_red", 6),
        runway_yellow=get("alerts.thresholds.runway_yellow", 12),
        revenue_growth_yellow=get("alerts.thresholds.revenue_growth_yellow", 20),
        revenue_growth_red=get("alerts.thresholds.revenue_growth_red", 0),
        gross_margin_red=get("alerts.thresholds.gross_margin_red", 20),
        headcount_churn_red=get("alerts.thresholds.headcount_churn_red", 20),
    )
