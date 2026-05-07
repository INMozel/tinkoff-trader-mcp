"""Market analysis: indicators, regime detection, universe scanning."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .universe import UNIVERSE, get_sector


# ---------- Indicators ----------

def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([(h - l), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0):
    m = sma(s, n)
    sd = s.rolling(n).std()
    return m, m + k * sd, m - k * sd


# ---------- Regime detection ----------

def detect_regime(df: pd.DataFrame) -> dict:
    """Classify market regime: trending / ranging / volatile."""
    close = df["close"].dropna()
    if len(close) < 60:
        return {"regime": "insufficient_data", "trend": 0, "vol": 0}

    ret = close.pct_change().dropna()
    vol_30d = ret.tail(30).std() * np.sqrt(252)
    vol_90d = ret.tail(90).std() * np.sqrt(252)

    ma20 = sma(close, 20).iloc[-1]
    ma60 = sma(close, 60).iloc[-1]
    last = close.iloc[-1]
    trend_strength = (ma20 - ma60) / ma60 if ma60 else 0

    # ADX-like: directional movement
    h, l = df["high"], df["low"]
    up_move = h.diff()
    dn_move = -l.diff()
    plus_dm = up_move.where((up_move > dn_move) & (up_move > 0), 0)
    minus_dm = dn_move.where((dn_move > up_move) & (dn_move > 0), 0)
    atr14 = atr(df, 14)
    plus_di = 100 * plus_dm.rolling(14).mean() / atr14
    minus_di = 100 * minus_dm.rolling(14).mean() / atr14
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    adx = dx.rolling(14).mean().iloc[-1] if len(dx) >= 28 else None

    if adx is not None and adx > 25:
        regime = "trending_up" if trend_strength > 0 else "trending_down"
    elif vol_30d > vol_90d * 1.5:
        regime = "volatile"
    else:
        regime = "ranging"

    return {
        "regime": regime,
        "trend_strength_pct": round(trend_strength * 100, 2),
        "vol_30d_annualized": round(vol_30d * 100, 2),
        "vol_90d_annualized": round(vol_90d * 100, 2),
        "adx": round(adx, 1) if adx else None,
        "last_price": round(last, 2),
        "ma20": round(ma20, 2),
        "ma60": round(ma60, 2),
    }


# ---------- Universe scan ----------

def scan_universe(
    days: int = 365,
    min_turnover_rub: float = 50_000_000,
) -> pd.DataFrame:
    """Scan UNIVERSE: liquidity, regime, momentum, volatility."""
    from .client import fetch_candles
    rows = []
    for ticker, figi in UNIVERSE.items():
        try:
            df = fetch_candles(figi, days=days)
            if len(df) < 60:
                continue
            avg_turnover = df["turnover"].tail(60).mean()
            if avg_turnover < min_turnover_rub:
                continue
            close = df["close"]
            r = detect_regime(df)
            ret_30 = (close.iloc[-1] / close.iloc[-30] - 1) * 100 if len(close) > 30 else None
            ret_90 = (close.iloc[-1] / close.iloc[-90] - 1) * 100 if len(close) > 90 else None
            rsi14 = rsi(close, 14).iloc[-1]
            rows.append({
                "ticker": ticker,
                "sector": get_sector(ticker),
                "last": round(close.iloc[-1], 2),
                "avg_turnover_M": round(avg_turnover / 1e6, 1),
                "regime": r["regime"],
                "ret_30d_pct": round(ret_30, 2) if ret_30 is not None else None,
                "ret_90d_pct": round(ret_90, 2) if ret_90 is not None else None,
                "vol_30d_pct": r["vol_30d_annualized"],
                "rsi14": round(rsi14, 1) if not pd.isna(rsi14) else None,
                "adx": r["adx"],
                "trend_pct": r["trend_strength_pct"],
            })
        except Exception as e:
            rows.append({"ticker": ticker, "error": str(e)[:80]})
    return pd.DataFrame(rows)


def find_pairs(min_corr: float = 0.7, days: int = 365) -> pd.DataFrame:
    """Find cointegrated pairs (Engle-Granger)."""
    from itertools import combinations

    from statsmodels.tsa.stattools import coint
    from .client import fetch_candles

    closes = {}
    for t, figi in UNIVERSE.items():
        try:
            df = fetch_candles(figi, days=days)
            if len(df) >= 200:
                closes[t] = df["close"]
        except Exception:
            pass

    rows = []
    tickers = list(closes)
    for a, b in combinations(tickers, 2):
        s1, s2 = closes[a].align(closes[b], join="inner")
        if len(s1) < 200:
            continue
        cc = s1.pct_change().corr(s2.pct_change())
        if abs(cc) < min_corr:
            continue
        try:
            score, pval, _ = coint(s1.values, s2.values)
        except Exception:
            continue
        if pval > 0.10:
            continue
        # OLS hedge ratio on log prices
        x = np.log(s1.values)
        y = np.log(s2.values)
        beta = np.cov(x, y, ddof=0)[0, 1] / np.var(x)
        rows.append({
            "pair": f"{a}/{b}",
            "x": a, "y": b,
            "corr": round(cc, 3),
            "coint_pval": round(pval, 4),
            "hedge_ratio": round(beta, 4),
            "samples": len(s1),
        })
    return pd.DataFrame(rows).sort_values("coint_pval")
