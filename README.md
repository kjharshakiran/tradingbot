# tradingbot

A three-phase algorithmic trading framework on Interactive Brokers: **backtest → paper → live**, running the same strategy code in every phase.

- **Strategies:** SMA crossover (with and without risk sizing), EMA trend, MACD trend, Donchian breakout, Bollinger Band reversion, RSI + ATR, and two custom indicator systems
- **Risk:** risk-based position sizing, drawdown and losing-streak circuit breakers (`risk/`)
- **Config:** one TOML profile per symbol and strategy (`configs/`)
- **Ops:** email trade notifications, console and HTML reports, and a small Flask dashboard (`webapp.py`)

## Run

```bash
pip install -r requirements.txt
cp .env.example .env               # SMTP settings for trade notifications

./backtest --list                  # list strategies
./backtest sma_crossover default   # backtest a strategy with a config profile

pip install -r requirements-ib.txt # needs IB Gateway or TWS running
./papertrade sma_crossover default
./livetrade sma_crossover_risk default

python webapp.py                   # dashboard on http://127.0.0.1:5050
```

## Layout

| Path | What it holds |
|---|---|
| `engine/` | Backtest, paper and live runners, IB data store, sizers |
| `strategies/` | Strategy implementations |
| `risk/` | Position sizing and risk manager |
| `configs/` | TOML profiles (symbol, dates, timeframe, parameters) |
| `reports/`, `notifications/` | Analyzers, dashboards, email alerts |
| `tests/` | Strategy tests |

Educational project, not investment advice. Paper trade before going live.
