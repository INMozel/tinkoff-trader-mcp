"""Order placement — DRY-RUN by default, with explicit safety checks."""
from __future__ import annotations

import os
from typing import Literal

from t_tech.invest.schemas import OrderDirection, OrderType

from .client import tinkoff_client, get_account_id, get_instruments_meta, _q2f, get_last_price


def is_live_trading_enabled() -> bool:
    """Live trading disabled by default. Set TINKOFF_LIVE_TRADING=YES_I_KNOW to enable."""
    return os.environ.get("TINKOFF_LIVE_TRADING") == "YES_I_KNOW"


def place_order(
    figi: str,
    direction: Literal["buy", "sell"],
    lots: int,
    order_type: Literal["market", "limit"] = "limit",
    limit_price: float | None = None,
    dry_run: bool | None = None,
) -> dict:
    """Place order. DRY-RUN by default — set dry_run=False AND env TINKOFF_LIVE_TRADING=YES_I_KNOW.

    Args:
        figi: Instrument FIGI
        direction: "buy" or "sell"
        lots: Number of lots
        order_type: "market" or "limit"
        limit_price: Required for limit orders
        dry_run: If None, defaults to True unless env flag set
    """
    if dry_run is None:
        dry_run = not is_live_trading_enabled()

    acct = get_account_id()
    if not acct and not dry_run:
        return {"error": "TINKOFF_ACCOUNT_ID required for live trading"}

    meta = get_instruments_meta().get(figi, {})
    ticker = meta.get("ticker", figi)
    lot_size = meta.get("lot", 1)

    if order_type == "limit" and limit_price is None:
        return {"error": "limit_price required for limit order"}

    last = get_last_price(figi)
    notional = lots * lot_size * (limit_price or last)

    if dry_run:
        return {
            "dry_run": True,
            "ticker": ticker,
            "figi": figi,
            "direction": direction,
            "lots": lots,
            "shares": lots * lot_size,
            "order_type": order_type,
            "limit_price": limit_price,
            "last_price": last,
            "estimated_notional_rub": round(notional, 2),
            "note": "Order NOT placed. Set TINKOFF_LIVE_TRADING=YES_I_KNOW + dry_run=False to execute.",
        }

    # Live execution
    direction_enum = OrderDirection.ORDER_DIRECTION_BUY if direction == "buy" else OrderDirection.ORDER_DIRECTION_SELL
    order_type_enum = OrderType.ORDER_TYPE_LIMIT if order_type == "limit" else OrderType.ORDER_TYPE_MARKET

    with tinkoff_client() as cli:
        if order_type == "limit":
            from t_tech.invest.schemas import Quotation
            units = int(limit_price)
            nano = int((limit_price - units) * 1e9)
            price_q = Quotation(units=units, nano=nano)
        else:
            price_q = None

        resp = cli.orders.post_order(
            figi=figi,
            quantity=lots,
            price=price_q,
            direction=direction_enum,
            account_id=acct,
            order_type=order_type_enum,
        )
        return {
            "dry_run": False,
            "order_id": resp.order_id,
            "ticker": ticker,
            "direction": direction,
            "lots": lots,
            "executed_lots": resp.lots_executed,
            "status": resp.execution_report_status.name,
            "executed_price": _q2f(resp.executed_order_price) if resp.executed_order_price else None,
        }


def cancel_order(order_id: str, dry_run: bool | None = None) -> dict:
    if dry_run is None:
        dry_run = not is_live_trading_enabled()
    if dry_run:
        return {"dry_run": True, "order_id": order_id, "note": "Cancellation not executed"}
    acct = get_account_id()
    with tinkoff_client() as cli:
        resp = cli.orders.cancel_order(account_id=acct, order_id=order_id)
        return {"dry_run": False, "order_id": order_id, "cancelled_at": resp.time.isoformat()}
