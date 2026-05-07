# 🤖 Tinkoff Trader MCP

Autonomous trading [Model Context Protocol](https://modelcontextprotocol.io/) server for **Tinkoff Invest API**.
Plug it into any MCP-compatible AI agent (Hermes, Claude Desktop, Cursor) and the model can analyze the РФ stock market, backtest strategies, size positions, and (optionally) place real orders.

> ⚠️ **Trading involves real risk of loss.** Live execution is OFF by default. Read the safety section.

## Features

- 🔍 **Market analysis** — universe scan with regime classification (trending / ranging / volatile), momentum, RSI, ADX
- 🧪 **Backtesting** — 5 built-in strategies (Donchian breakout, ATR-trailed momentum, Bollinger MR, RSI MR, MA cross) with vectorized engine
- 🪢 **Pair trading** — Engle-Granger cointegration scanner across the liquid universe
- 💼 **Portfolio inspection** — positions, P&L, cash, exposure with markdown reports
- 📐 **Risk management** — ATR-based position sizing, Kelly fraction, exposure caps
- 📤 **Order execution** — DRY-RUN by default; real orders gated by an explicit env flag
- 📊 **Markdown reports** — every analytical tool returns a human-readable report alongside JSON data

## Installation

```bash
pip install tinkoff-trader-mcp
# or from source
git clone https://github.com/mozel-igor/tinkoff-trader-mcp
cd tinkoff-trader-mcp
pip install -e .
```

## Configuration

Set environment variables:

```bash
export TINKOFF_TOKEN="t.xxxxxxxxxxxxx"          # required (read-only OK for analysis)
export TINKOFF_ACCOUNT_ID="2013664208"          # required for portfolio/orders
export TINKOFF_MODE="real"                       # or "sandbox"
# Optional, ONLY if you accept the risks:
# export TINKOFF_LIVE_TRADING="YES_I_KNOW"       # required to actually place orders
```

Generate a token at https://www.tbank.ru/invest/settings/api/

## Usage with Hermes Agent

In your `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  tinkoff:
    command: tinkoff-trader-mcp
    env:
      TINKOFF_TOKEN: t.xxxxxxxxxxxxx
      TINKOFF_ACCOUNT_ID: "2013664208"
      TINKOFF_MODE: real
```

## Usage with Claude Desktop

`claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tinkoff": {
      "command": "tinkoff-trader-mcp",
      "env": {
        "TINKOFF_TOKEN": "t.xxxxxxxxxxxxx",
        "TINKOFF_ACCOUNT_ID": "2013664208",
        "TINKOFF_MODE": "real"
      }
    }
  }
}
```

## Tools

| Tool | Description |
|---|---|
| `get_portfolio` | Current account state with P&L per position |
| `get_orders` | Active working orders |
| `get_operations` | Recent trade/dividend/fee history |
| `list_universe` | Supported tickers with sectors |
| `last_price` | Last price for a ticker |
| `scan_universe` | Rank liquid РФ stocks by regime, momentum, RSI |
| `analyze_instrument` | Deep single-ticker analysis (regime + indicators) |
| `find_pairs` | Cointegrated pairs (Engle-Granger) |
| `backtest_strategy` | Backtest one of 5 strategies |
| `position_size` | ATR-based position sizing |
| `place_order` | Place buy/sell order (DRY-RUN by default) |
| `cancel_order` | Cancel an active order |

## Strategies

- `momentum_donchian` — N-day high breakout, exit on M-day low
- `momentum_atr` — Donchian entry with ATR trailing stop (more robust)
- `mean_reversion_bb` — Bollinger band reversion to mean
- `rsi_mr` — RSI<30 long / RSI>70 short, exit at 50
- `ma_cross` — Classic fast/slow SMA crossover

## Safety Model

Live trading is gated behind **two simultaneous conditions**:

1. Environment: `TINKOFF_LIVE_TRADING=YES_I_KNOW`
2. Tool argument: `dry_run=false`

If either is missing, `place_order` returns a simulated response with the would-be order details. This makes it safe to let an LLM call the tool during exploration — it cannot accidentally fire real orders without you explicitly opting in.

Additional safety:
- Rate-limited Tinkoff API calls (5 req/sec)
- Position-size tool refuses orders below 1 lot
- All tools return both human-readable markdown and structured JSON

## Example agent prompts

> "Просканируй рынок, найди топ-3 акции в трендовом режиме с RSI < 60, прогони бэктест momentum_atr на каждой за 2 года"

> "Покажи мой портфель и предложи ребалансировку, если экспозиция в одном секторе > 40%"

> "Найди пары с p-value < 0.05, забэктести z-score стратегию"

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check src/
```

## License

MIT — see [LICENSE](LICENSE).

## Disclaimer

This software is provided for educational and research purposes. The authors are not registered investment advisors. Past performance of backtested strategies does not predict future returns. Trading the Russian stock market involves substantial risk including total loss of capital. Use at your own risk.
