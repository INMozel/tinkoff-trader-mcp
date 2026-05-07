"""Markdown report generation."""
from __future__ import annotations

import pandas as pd


def portfolio_report(portfolio: dict) -> str:
    if "error" in portfolio:
        return f"❌ Portfolio error: {portfolio['error']}"

    total = portfolio["total_value_rub"]
    cash = portfolio["cash_rub"]
    equity = portfolio["equity_rub"]
    yld = portfolio["expected_yield_pct"]

    lines = [
        "# 📊 Portfolio Report",
        "",
        f"**Total value:** {total:,.0f} ₽",
        f"**Cash:** {cash:,.0f} ₽ ({cash/total*100:.1f}%)",
        f"**Equity:** {equity:,.0f} ₽ ({equity/total*100:.1f}%)",
        f"**Expected yield:** {yld:+.2f}%",
        "",
        "## Positions",
        "",
    ]
    shares = [p for p in portfolio["positions"] if p["type"] == "share"]
    if not shares:
        lines.append("_No equity positions_")
    else:
        for p in sorted(shares, key=lambda x: -x["value_rub"]):
            sign = "🟢" if p["pnl_pct"] >= 0 else "🔴"
            lines.append(
                f"- {sign} **{p['ticker']}** — {p['quantity']:.0f} шт × "
                f"{p['current_price']:.2f} = {p['value_rub']:,.0f} ₽ "
                f"({p['pnl_pct']:+.2f}%)"
            )
    return "\n".join(lines)


def scan_report(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No instruments matched scan criteria_"
    lines = ["# 🔍 Universe Scan", ""]
    df = df.dropna(subset=["regime"]).copy()
    by_regime = df.groupby("regime").size().to_dict()
    lines.append("**Regime distribution:** " + ", ".join(f"{k}={v}" for k, v in by_regime.items()))
    lines.append("")
    lines.append("## Top momentum (90d)")
    top = df.nlargest(5, "ret_90d_pct")
    for _, r in top.iterrows():
        lines.append(f"- **{r['ticker']}** ({r['sector']}): {r['ret_90d_pct']:+.1f}% / RSI {r['rsi14']:.0f} / regime: {r['regime']}")
    lines.append("")
    lines.append("## Most oversold (RSI)")
    oversold = df.nsmallest(5, "rsi14")
    for _, r in oversold.iterrows():
        lines.append(f"- **{r['ticker']}**: RSI {r['rsi14']:.0f} / 30d {r['ret_30d_pct']:+.1f}%")
    return "\n".join(lines)


def backtest_report(result: dict) -> str:
    s = result
    return (
        f"# 📈 Backtest: {s['strategy']}\n\n"
        f"- Trades: {s['trades']}\n"
        f"- Win rate: {s['win_rate']:.1%}\n"
        f"- Avg P&L: {s['avg_pnl_pct']:+.3f}%\n"
        f"- Total return: {s['total_return_pct']:+.2f}%\n"
        f"- Sharpe: {s['sharpe']}\n"
        f"- Max DD: {s['max_dd_pct']:.2f}%\n"
        f"- Final equity: {s['final_equity']:,.0f} ₽\n"
    )
