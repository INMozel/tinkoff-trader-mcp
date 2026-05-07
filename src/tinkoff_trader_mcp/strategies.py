"""Trading strategies — signal generators."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .analysis import atr, rsi, sma, bollinger


def momentum_donchian(df: pd.DataFrame, entry_n: int = 20, exit_n: int = 10) -> pd.Series:
    """Donchian channel breakout. Long-only.
    Long when close > rolling max(entry_n).
    Exit when close < rolling min(exit_n).
    """
    close = df["close"]
    upper = close.rolling(entry_n).max().shift(1)
    lower = close.rolling(exit_n).min().shift(1)
    pos = pd.Series(0, index=close.index)
    state = 0
    for i in range(len(close)):
        if state == 0 and i > entry_n and close.iloc[i] > upper.iloc[i]:
            state = 1
        elif state == 1 and i > exit_n and close.iloc[i] < lower.iloc[i]:
            state = 0
        pos.iloc[i] = state
    return pos


def mean_reversion_bollinger(
    df: pd.DataFrame, n: int = 20, k: float = 2.0, exit_at_mean: bool = True
) -> pd.Series:
    """Bollinger bands mean reversion.
    Long when close < lower band, short when close > upper.
    Exit at mean (or opposite band).
    """
    close = df["close"]
    m, up, lo = bollinger(close, n, k)
    pos = pd.Series(0, index=close.index)
    state = 0
    for i in range(n + 1, len(close)):
        c = close.iloc[i]
        if state == 0:
            if c < lo.iloc[i]:
                state = 1
            elif c > up.iloc[i]:
                state = -1
        elif state == 1 and c >= m.iloc[i]:
            state = 0
        elif state == -1 and c <= m.iloc[i]:
            state = 0
        pos.iloc[i] = state
    return pos


def rsi_mean_reversion(df: pd.DataFrame, n: int = 14, lo: int = 30, hi: int = 70) -> pd.Series:
    """RSI extremes mean reversion."""
    r = rsi(df["close"], n)
    pos = pd.Series(0, index=df.index)
    state = 0
    for i in range(n + 1, len(df)):
        v = r.iloc[i]
        if pd.isna(v):
            continue
        if state == 0:
            if v < lo:
                state = 1
            elif v > hi:
                state = -1
        elif state == 1 and v > 50:
            state = 0
        elif state == -1 and v < 50:
            state = 0
        pos.iloc[i] = state
    return pos


def ma_crossover(df: pd.DataFrame, fast: int = 20, slow: int = 50) -> pd.Series:
    """Simple MA crossover. Long when fast > slow."""
    f = sma(df["close"], fast)
    s = sma(df["close"], slow)
    return (f > s).astype(int)


def momentum_with_atr_stop(
    df: pd.DataFrame,
    entry_n: int = 20,
    atr_mult: float = 2.0,
    atr_n: int = 14,
) -> pd.Series:
    """Donchian breakout with ATR trailing stop. More robust than fixed exit_n."""
    close = df["close"]
    upper = close.rolling(entry_n).max().shift(1)
    a = atr(df, atr_n)
    pos = pd.Series(0, index=close.index)
    state = 0
    trail = 0.0
    for i in range(len(close)):
        c = close.iloc[i]
        if pd.isna(a.iloc[i]):
            continue
        if state == 0 and i > entry_n and c > upper.iloc[i]:
            state = 1
            trail = c - atr_mult * a.iloc[i]
        elif state == 1:
            new_trail = c - atr_mult * a.iloc[i]
            if new_trail > trail:
                trail = new_trail
            if c < trail:
                state = 0
        pos.iloc[i] = state
    return pos


STRATEGY_REGISTRY = {
    "momentum_donchian": momentum_donchian,
    "momentum_atr": momentum_with_atr_stop,
    "mean_reversion_bb": mean_reversion_bollinger,
    "rsi_mr": rsi_mean_reversion,
    "ma_cross": ma_crossover,
}
