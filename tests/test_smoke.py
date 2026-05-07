"""Smoke tests — no network calls, just imports and pure-logic functions."""
import numpy as np
import pandas as pd

from tinkoff_trader_mcp import analysis, backtest, strategies, risk, universe


def make_synthetic_df(n=300, trend=0.0005, vol=0.02, seed=42):
    rng = np.random.default_rng(seed)
    rets = rng.normal(trend, vol, n)
    close = 100 * np.exp(np.cumsum(rets))
    high = close * (1 + np.abs(rng.normal(0, 0.005, n)))
    low = close * (1 - np.abs(rng.normal(0, 0.005, n)))
    open_ = np.r_[100, close[:-1]]
    vol_arr = rng.integers(1000, 10000, n)
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    df = pd.DataFrame({
        "open": open_, "high": high, "low": low, "close": close, "volume": vol_arr,
    }, index=idx)
    df["turnover"] = df["close"] * df["volume"]
    return df


def test_universe_lookup():
    assert universe.get_figi("SBER") == "BBG004730N88"
    assert universe.get_sector("GAZP") == "oilgas"
    assert universe.get_figi("UNKNOWN") is None


def test_indicators():
    df = make_synthetic_df()
    assert not analysis.atr(df).dropna().empty
    assert not analysis.rsi(df["close"]).dropna().empty
    m, u, l = analysis.bollinger(df["close"])
    valid = m.dropna().index
    assert (u.loc[valid] >= m.loc[valid]).all()
    assert (l.loc[valid] <= m.loc[valid]).all()


def test_regime_detection():
    df = make_synthetic_df(trend=0.002)  # strong uptrend
    r = analysis.detect_regime(df)
    assert "regime" in r
    assert r["regime"] != "insufficient_data"


def test_backtest_runs():
    df = make_synthetic_df(n=500, trend=0.001)
    res = backtest.run_backtest(df, strategies.momentum_donchian, name="test")
    assert res.trades >= 0
    d = res.to_dict()
    assert "total_return_pct" in d


def test_all_strategies_produce_signals():
    df = make_synthetic_df(n=500)
    for name, fn in strategies.STRATEGY_REGISTRY.items():
        sig = fn(df)
        assert len(sig) == len(df), f"{name} returned wrong length"
        assert set(sig.unique()).issubset({-1, 0, 1}), f"{name} bad values"


def test_position_sizing():
    df = make_synthetic_df()
    out = risk.atr_position_size(
        capital=100_000, entry_price=100, df=df, risk_pct=0.01, lot_size=10
    )
    assert "lots" in out


def test_kelly():
    f = risk.kelly_fraction(0.55, 1.5, 1.0)
    assert 0 <= f <= 0.25
