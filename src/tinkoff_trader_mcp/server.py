"""Tinkoff Trader MCP Server — exposes trading tools via Model Context Protocol."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from . import analysis, backtest, portfolio, reports, risk, strategies, trading
from .client import fetch_candles, get_last_price
from .universe import UNIVERSE, get_figi

logger = logging.getLogger("tinkoff-trader-mcp")
server = Server("tinkoff-trader")


# ----------------------------- TOOL DEFINITIONS -----------------------------

TOOLS: list[Tool] = [
    Tool(
        name="get_portfolio",
        description="Fetch current account portfolio: positions, P&L, cash, exposure. Returns markdown report + structured data.",
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="get_orders",
        description="List active (working) orders on the account.",
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="get_operations",
        description="List recent operations (trades, dividends, fees).",
        inputSchema={
            "type": "object",
            "properties": {"days": {"type": "integer", "default": 30}},
        },
    ),
    Tool(
        name="scan_universe",
        description="Scan liquid РФ stocks: regime classification, momentum, RSI, ADX. Returns ranked table.",
        inputSchema={
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 365},
                "min_turnover_rub": {"type": "number", "default": 50000000},
            },
        },
    ),
    Tool(
        name="analyze_instrument",
        description="Deep analysis of a single ticker: regime, indicators, key levels.",
        inputSchema={
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "days": {"type": "integer", "default": 365},
            },
            "required": ["ticker"],
        },
    ),
    Tool(
        name="find_pairs",
        description="Find cointegrated pairs (Engle-Granger) for pair trading.",
        inputSchema={
            "type": "object",
            "properties": {
                "min_corr": {"type": "number", "default": 0.7},
                "days": {"type": "integer", "default": 365},
            },
        },
    ),
    Tool(
        name="backtest_strategy",
        description="Backtest a strategy on a ticker. Strategies: momentum_donchian, momentum_atr, mean_reversion_bb, rsi_mr, ma_cross.",
        inputSchema={
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "strategy": {"type": "string"},
                "days": {"type": "integer", "default": 730},
                "params": {"type": "object", "default": {}},
            },
            "required": ["ticker", "strategy"],
        },
    ),
    Tool(
        name="position_size",
        description="Calculate ATR-based position size given capital, risk %, and ticker. Returns lots, stop price, risk amount.",
        inputSchema={
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "capital": {"type": "number"},
                "risk_pct": {"type": "number", "default": 0.01},
                "atr_mult": {"type": "number", "default": 2.0},
            },
            "required": ["ticker", "capital"],
        },
    ),
    Tool(
        name="place_order",
        description="Place an order. DRY-RUN by default. To execute live: set TINKOFF_LIVE_TRADING=YES_I_KNOW env AND pass dry_run=false.",
        inputSchema={
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "direction": {"type": "string", "enum": ["buy", "sell"]},
                "lots": {"type": "integer"},
                "order_type": {"type": "string", "enum": ["market", "limit"], "default": "limit"},
                "limit_price": {"type": "number"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["ticker", "direction", "lots"],
        },
    ),
    Tool(
        name="cancel_order",
        description="Cancel an active order by order_id. DRY-RUN by default.",
        inputSchema={
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "dry_run": {"type": "boolean", "default": True},
            },
            "required": ["order_id"],
        },
    ),
    Tool(
        name="last_price",
        description="Get last price for a ticker.",
        inputSchema={
            "type": "object",
            "properties": {"ticker": {"type": "string"}},
            "required": ["ticker"],
        },
    ),
    Tool(
        name="list_universe",
        description="List supported tickers with sectors.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


@server.list_tools()
async def list_tools() -> list[Tool]:
    return TOOLS


# ----------------------------- TOOL DISPATCH -----------------------------

def _resolve_figi(ticker: str) -> str:
    figi = get_figi(ticker)
    if not figi:
        raise ValueError(f"Unknown ticker: {ticker}. Use list_universe to see supported tickers.")
    return figi


async def _call(name: str, args: dict[str, Any]) -> Any:
    if name == "get_portfolio":
        p = portfolio.get_portfolio()
        return {"report_md": reports.portfolio_report(p), "data": p}

    if name == "get_orders":
        return {"orders": portfolio.get_orders()}

    if name == "get_operations":
        return {"operations": portfolio.get_operations(days=args.get("days", 30))}

    if name == "scan_universe":
        df = analysis.scan_universe(
            days=args.get("days", 365),
            min_turnover_rub=args.get("min_turnover_rub", 50_000_000),
        )
        return {
            "report_md": reports.scan_report(df),
            "data": df.to_dict(orient="records"),
        }

    if name == "analyze_instrument":
        figi = _resolve_figi(args["ticker"])
        df = fetch_candles(figi, days=args.get("days", 365))
        regime = analysis.detect_regime(df)
        from .analysis import rsi
        regime["rsi14"] = round(float(rsi(df["close"]).iloc[-1]), 1)
        return {"ticker": args["ticker"], **regime}

    if name == "find_pairs":
        df = analysis.find_pairs(
            min_corr=args.get("min_corr", 0.7),
            days=args.get("days", 365),
        )
        return {"pairs": df.to_dict(orient="records")}

    if name == "backtest_strategy":
        figi = _resolve_figi(args["ticker"])
        strat_name = args["strategy"]
        if strat_name not in strategies.STRATEGY_REGISTRY:
            raise ValueError(
                f"Unknown strategy. Available: {list(strategies.STRATEGY_REGISTRY)}"
            )
        df = fetch_candles(figi, days=args.get("days", 730))
        params = args.get("params", {})
        fn = strategies.STRATEGY_REGISTRY[strat_name]
        signal_fn = lambda d: fn(d, **params)
        result = backtest.run_backtest(df, signal_fn, name=f"{strat_name}({args['ticker']})")
        d = result.to_dict()
        return {"report_md": reports.backtest_report(d), "data": d}

    if name == "position_size":
        figi = _resolve_figi(args["ticker"])
        df = fetch_candles(figi, days=120)
        from .client import get_lot_size
        last = get_last_price(figi)
        return risk.atr_position_size(
            capital=args["capital"],
            entry_price=last,
            df=df,
            risk_pct=args.get("risk_pct", 0.01),
            atr_mult=args.get("atr_mult", 2.0),
            lot_size=get_lot_size(figi),
        )

    if name == "place_order":
        figi = _resolve_figi(args["ticker"])
        return trading.place_order(
            figi=figi,
            direction=args["direction"],
            lots=args["lots"],
            order_type=args.get("order_type", "limit"),
            limit_price=args.get("limit_price"),
            dry_run=args.get("dry_run", True),
        )

    if name == "cancel_order":
        return trading.cancel_order(
            order_id=args["order_id"],
            dry_run=args.get("dry_run", True),
        )

    if name == "last_price":
        figi = _resolve_figi(args["ticker"])
        return {"ticker": args["ticker"], "price": get_last_price(figi)}

    if name == "list_universe":
        from .universe import SECTOR_MAP
        return {
            "tickers": [
                {"ticker": t, "figi": f, "sector": SECTOR_MAP.get(t, "other")}
                for t, f in UNIVERSE.items()
            ]
        }

    raise ValueError(f"Unknown tool: {name}")


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        result = await _call(name, arguments or {})
        if isinstance(result, dict) and "report_md" in result:
            md = result.pop("report_md")
            payload = md + "\n\n```json\n" + json.dumps(result, ensure_ascii=False, default=str, indent=2)[:4000] + "\n```"
        else:
            payload = json.dumps(result, ensure_ascii=False, default=str, indent=2)
        return [TextContent(type="text", text=payload)]
    except Exception as e:
        logger.exception("Tool %s failed", name)
        return [TextContent(type="text", text=f"❌ Error in {name}: {e}")]


# ----------------------------- ENTRYPOINT -----------------------------

async def _run():
    async with stdio_server() as (r, w):
        await server.run(r, w, server.create_initialization_options())


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(_run())


if __name__ == "__main__":
    main()
