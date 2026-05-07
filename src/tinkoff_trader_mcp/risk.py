"""Risk management: position sizing, stop-loss calculation, exposure limits."""
from __future__ import annotations

import math

import pandas as pd

from .analysis import atr


def kelly_fraction(win_rate: float, avg_win: float, avg_loss: float) -> float:
    """Kelly criterion. Returns fraction of capital to bet [0, 1]."""
    if avg_loss <= 0 or win_rate <= 0:
        return 0
    b = avg_win / avg_loss
    f = (win_rate * b - (1 - win_rate)) / b
    return max(0.0, min(0.25, f))  # cap at 25% (fractional Kelly)


def atr_position_size(
    capital: float,
    entry_price: float,
    df: pd.DataFrame,
    risk_pct: float = 0.01,
    atr_mult: float = 2.0,
    atr_n: int = 14,
    lot_size: int = 1,
) -> dict:
    """Position size based on ATR stop and risk-per-trade.

    Returns dict with: lots, shares, capital_at_risk, stop_price.
    """
    a = atr(df, atr_n).iloc[-1]
    if pd.isna(a) or a <= 0:
        return {"error": "ATR unavailable"}
    stop_distance = atr_mult * a
    risk_per_share = stop_distance
    capital_at_risk = capital * risk_pct
    shares_raw = capital_at_risk / risk_per_share
    lots = int(shares_raw // lot_size)
    if lots < 1:
        return {
            "lots": 0,
            "reason": "position too small for given risk",
            "min_capital_for_1_lot": round(lot_size * risk_per_share / risk_pct, 0),
        }
    return {
        "lots": lots,
        "shares": lots * lot_size,
        "capital_at_risk_rub": round(lots * lot_size * risk_per_share, 2),
        "stop_price": round(entry_price - stop_distance, 4),
        "stop_distance_pct": round(stop_distance / entry_price * 100, 2),
        "atr": round(a, 4),
        "notional_rub": round(lots * lot_size * entry_price, 2),
    }


def check_exposure(
    portfolio: dict,
    new_notional: float,
    max_position_pct: float = 0.20,
    max_sector_pct: float = 0.40,
    new_sector: str | None = None,
) -> dict:
    """Validate new position against exposure limits."""
    total = portfolio.get("total_value_rub", 0)
    if total <= 0:
        return {"ok": False, "reason": "no equity"}

    new_pct = new_notional / total
    issues = []
    if new_pct > max_position_pct:
        issues.append(f"position {new_pct:.1%} exceeds {max_position_pct:.0%} cap")

    # sector check would need ticker mapping; left as TODO

    return {
        "ok": len(issues) == 0,
        "new_position_pct": round(new_pct * 100, 2),
        "issues": issues,
    }
