# Session Log

## Session 1 — Initial Implementation (All 3 Phases)

### What was built

All three phases of the trading bot have been implemented:

**Phase 1 — Backtesting:**
- `config/settings.py` — Central config (cash, commission, symbol, SMA periods, IB ports, risk params)
- `data/download_data.py` — Yahoo Finance OHLCV downloader with CSV caching
- `strategies/sma_crossover.py` — SMA crossover strategy (buy on fast > slow, sell on cross-under)
- `run_backtest.py` — Cerebro setup with Sharpe/drawdown/returns analyzers

**Phase 2 — Paper Trading:**
- `config/logging_config.py` — Console + daily rotating file logging
- `run_paper.py` — IB paper trading runner (port 7497)

**Phase 3 — Live Trading with Risk Management:**
- `risk/position_sizer.py` — Risk-based position sizer (% of portfolio per trade)
- `risk/risk_manager.py` — Max drawdown (20%) and consecutive loss (5) limits
- `strategies/sma_crossover_risk.py` — SMA strategy with risk manager integration
- `notifications/notifier.py` — Email/log alerts for trades and risk events
- `run_live.py` — Live runner with "YES I UNDERSTAND" confirmation prompt
- `tests/test_strategy.py` — 9 unit tests (all passing)

### Key decisions
- Using `backtrader-next` (import as `backtrader_next`) — the maintained fork that works on Python 3.10+
- Named internal notification method `_send_notification()` to avoid conflict with Backtrader's internal `_notify()` method
- Backtest uses single-share sizing by default; Phase 3's `RiskBasedSizer` provides proper 10% allocation sizing

### Verification
- `python run_backtest.py` — **Works.** 15 trades on AAPL 2020-2024, $100k → $100,062
- `python -m unittest tests.test_strategy -v` — **All 9 tests pass**
- Paper/live runners require IB TWS connection (not tested without it)

### What comes next
1. **Start Phase 1:** Run `python run_backtest.py` and study the output
2. **Experiment:** Try different SMA periods, symbols, date ranges in `config/settings.py`
3. **Phase 2:** Install TWS, create IB paper account, run `python run_paper.py`
4. **Phase 3:** After 2+ weeks of paper trading, try `python run_live.py` with small positions
