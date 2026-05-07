"""Portfolio inspection: positions, P&L, exposure."""
from __future__ import annotations

from .client import tinkoff_client, get_account_id, _q2f, get_instruments_meta


def get_portfolio() -> dict:
    """Fetch account portfolio with positions, cash, P&L."""
    acct = get_account_id()
    if not acct:
        return {"error": "TINKOFF_ACCOUNT_ID not set in environment"}

    meta = get_instruments_meta()
    with tinkoff_client() as cli:
        portfolio = cli.operations.get_portfolio(account_id=acct)
        positions = []
        for p in portfolio.positions:
            qty = _q2f(p.quantity)
            if qty == 0:
                continue
            cur_price = _q2f(p.current_price)
            avg_price = _q2f(p.average_position_price)
            yld = _q2f(p.expected_yield)
            ticker = meta.get(p.figi, {}).get("ticker", p.figi)
            positions.append({
                "ticker": ticker,
                "figi": p.figi,
                "type": p.instrument_type,
                "quantity": qty,
                "avg_price": round(avg_price, 4),
                "current_price": round(cur_price, 4),
                "value_rub": round(qty * cur_price, 2),
                "pnl_rub": round(yld, 2),
                "pnl_pct": round((cur_price / avg_price - 1) * 100, 2) if avg_price else 0,
            })

        total = _q2f(portfolio.total_amount_portfolio)
        cash_value = sum(p["value_rub"] for p in positions if p["type"] == "currency")
        equity_value = sum(p["value_rub"] for p in positions if p["type"] == "share")

        return {
            "account_id": acct,
            "total_value_rub": round(total, 2),
            "cash_rub": round(cash_value, 2),
            "equity_rub": round(equity_value, 2),
            "expected_yield_pct": round(_q2f(portfolio.expected_yield), 2),
            "positions": positions,
            "position_count": len([p for p in positions if p["type"] == "share"]),
        }


def get_orders() -> list[dict]:
    """List active orders."""
    acct = get_account_id()
    if not acct:
        return []
    meta = get_instruments_meta()
    with tinkoff_client() as cli:
        resp = cli.orders.get_orders(account_id=acct)
        return [{
            "order_id": o.order_id,
            "ticker": meta.get(o.figi, {}).get("ticker", o.figi),
            "direction": "buy" if o.direction.value == 1 else "sell",
            "quantity": o.lots_requested,
            "executed": o.lots_executed,
            "price": _q2f(o.initial_security_price),
            "status": o.execution_report_status.name,
        } for o in resp.orders]


def get_operations(days: int = 30) -> list[dict]:
    """Fetch historical operations."""
    from datetime import datetime, timedelta, timezone

    acct = get_account_id()
    if not acct:
        return []
    meta = get_instruments_meta()
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    with tinkoff_client() as cli:
        resp = cli.operations.get_operations(account_id=acct, from_=start, to=end)
        out = []
        for op in resp.operations:
            out.append({
                "id": op.id,
                "date": op.date.isoformat(),
                "ticker": meta.get(op.figi, {}).get("ticker", op.figi) if op.figi else None,
                "type": op.operation_type.name,
                "quantity": op.quantity,
                "price": _q2f(op.price) if op.price else None,
                "payment_rub": _q2f(op.payment) if op.payment else None,
                "state": op.state.name,
            })
        return out
