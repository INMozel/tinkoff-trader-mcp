"""Backtesting engine — vectorized, reusable across strategies."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Callable

import numpy as np
import pandas as pd


@dataclass
class BacktestResult:
    strategy: str
    trades: int
    win_rate: float
    avg_pnl_pct: float
    total_return_pct: float
    sharpe: float
    max_dd_pct: float
    final_equity: float
    trades_log: list[dict]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["trades_log"] = d["trades_log"][:50]  # cap for MCP response
        return d


def run_backtest(
    df: pd.DataFrame,
    signal_fn: Callable[[pd.DataFrame], pd.Series],
    *,
    name: str = "strategy",
    commission: float = 0.0005,
    slippage: float = 0.001,
    initial_equity: float = 100_000,
) -> BacktestResult:
    """Run backtest. signal_fn returns series of {-1, 0, +1} positions per bar."""
    sig = signal_fn(df).fillna(0).astype(int)
    close = df["close"]
    ret = close.pct_change().fillna(0)

    # Position changes -> trades
    pos = sig.shift(1).fillna(0)
    trade_change = (sig != sig.shift(1)) & (sig != 0)

    # Strategy returns (cost on entry + exit)
    strat_ret = pos * ret
    cost = (sig.diff().abs().fillna(0) * (commission + slippage))
    strat_ret = strat_ret - cost

    equity = (1 + strat_ret).cumprod() * initial_equity

    # Trade analysis
    trades = []
    in_trade = False
    entry_idx = None
    entry_price = None
    direction = 0
    for i, (ts, p) in enumerate(sig.items()):
        if not in_trade and p != 0:
            in_trade = True
            entry_idx = i
            entry_price = close.iloc[i]
            direction = p
        elif in_trade and (p == 0 or p != direction):
            exit_price = close.iloc[i]
            pnl_pct = direction * (exit_price / entry_price - 1) - 2 * (commission + slippage)
            trades.append({
                "entry": str(close.index[entry_idx]),
                "exit": str(close.index[i]),
                "direction": "long" if direction > 0 else "short",
                "pnl_pct": round(pnl_pct * 100, 3),
            })
            in_trade = (p != 0)
            if in_trade:
                entry_idx, entry_price, direction = i, close.iloc[i], p

    if not trades:
        return BacktestResult(name, 0, 0.0, 0.0, 0.0, 0.0, 0.0, initial_equity, [])

    pnls = [t["pnl_pct"] for t in trades]
    wins = sum(1 for p in pnls if p > 0)
    peak = equity.cummax()
    dd = (peak - equity) / peak
    sharpe = (strat_ret.mean() / strat_ret.std() * np.sqrt(252)) if strat_ret.std() > 0 else 0

    return BacktestResult(
        strategy=name,
        trades=len(trades),
        win_rate=round(wins / len(trades), 3),
        avg_pnl_pct=round(np.mean(pnls), 3),
        total_return_pct=round((equity.iloc[-1] / initial_equity - 1) * 100, 2),
        sharpe=round(float(sharpe), 2),
        max_dd_pct=round(float(dd.max() * 100), 2),
        final_equity=round(float(equity.iloc[-1]), 2),
        trades_log=trades,
    )
