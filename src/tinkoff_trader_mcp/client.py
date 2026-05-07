"""Tinkoff API wrapper with rate limiting, caching, and graceful errors."""
from __future__ import annotations

import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
from t_tech.invest import Client
from t_tech.invest.schemas import CandleInterval

# Rate limit: Tinkoff allows 300 req/min for market data
_RATE_LIMIT_RPS = 5.0
_last_call_at = 0.0


def _rate_limit():
    global _last_call_at
    elapsed = time.monotonic() - _last_call_at
    sleep = (1.0 / _RATE_LIMIT_RPS) - elapsed
    if sleep > 0:
        time.sleep(sleep)
    _last_call_at = time.monotonic()


def get_token() -> str:
    token = os.environ.get("TINKOFF_TOKEN") or os.environ.get("TINVEST_TOKEN")
    if not token:
        raise RuntimeError(
            "Tinkoff API token not set. Export TINKOFF_TOKEN environment variable. "
            "Generate at https://www.tbank.ru/invest/settings/api/"
        )
    return token


def get_account_id() -> str | None:
    """Real account ID from env, or None for sandbox/dry-run."""
    return os.environ.get("TINKOFF_ACCOUNT_ID")


def is_sandbox() -> bool:
    return os.environ.get("TINKOFF_MODE", "sandbox").lower() == "sandbox"


@contextmanager
def tinkoff_client():
    """Context manager yielding an authenticated Tinkoff client."""
    with Client(get_token()) as cli:
        yield cli


def _q2f(x) -> float:
    return float(x.units) + float(x.nano) / 1e9


def fetch_candles(
    figi: str,
    days: int = 365,
    interval: CandleInterval = CandleInterval.CANDLE_INTERVAL_DAY,
) -> pd.DataFrame:
    """Fetch OHLCV candles. Returns DataFrame indexed by datetime."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    rows = []
    cur = start
    with tinkoff_client() as cli:
        while cur < end:
            nxt = min(cur + timedelta(days=365), end)
            _rate_limit()
            resp = cli.market_data.get_candles(
                figi=figi, from_=cur, to=nxt, interval=interval
            )
            for c in resp.candles:
                rows.append({
                    "time": c.time,
                    "open": _q2f(c.open),
                    "high": _q2f(c.high),
                    "low": _q2f(c.low),
                    "close": _q2f(c.close),
                    "volume": int(c.volume),
                })
            cur = nxt
    if not rows:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = pd.DataFrame(rows).set_index("time").sort_index()
    df["turnover"] = df["close"] * df["volume"]
    return df


@lru_cache(maxsize=1)
def get_instruments_meta() -> dict[str, dict]:
    """Returns figi -> {ticker, lot, currency, name, min_increment}."""
    out = {}
    with tinkoff_client() as cli:
        _rate_limit()
        shares = cli.instruments.shares().instruments
        for s in shares:
            out[s.figi] = {
                "ticker": s.ticker,
                "lot": s.lot,
                "currency": s.currency,
                "name": s.name,
                "min_increment": _q2f(s.min_price_increment) if s.min_price_increment else 0.01,
                "country": s.country_of_risk,
            }
    return out


def get_lot_size(figi: str) -> int:
    return get_instruments_meta().get(figi, {}).get("lot", 1)


def get_last_price(figi: str) -> float:
    with tinkoff_client() as cli:
        _rate_limit()
        resp = cli.market_data.get_last_prices(figi=[figi])
        if not resp.last_prices:
            raise RuntimeError(f"No price for {figi}")
        return _q2f(resp.last_prices[0].price)
