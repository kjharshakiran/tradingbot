"""Smoke tests for the SMA Crossover strategy and CandleStore."""

import os
import sys
import tempfile
import unittest

# Ensure project root is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import backtrader_next as bt

from strategies.sma_crossover import SMACrossover
from strategies.sma_crossover_risk import SMACrossoverRisk
from risk.risk_manager import RiskManager
from risk.position_sizer import RiskBasedSizer


def _make_cerebro_with_random_data(strategy_cls, **kwargs):
    """Create a Cerebro with synthetic data for testing."""
    import pandas as pd
    import numpy as np
    import tempfile

    # Generate synthetic OHLCV data with a trend to trigger crossovers
    np.random.seed(42)
    dates = pd.bdate_range("2022-01-01", periods=200)
    # Create a price series with an uptrend then downtrend to ensure crossovers
    base = 100 + np.cumsum(np.concatenate([
        np.random.normal(0.3, 1, 100),   # uptrend
        np.random.normal(-0.3, 1, 100),  # downtrend
    ]))
    df = pd.DataFrame({
        "Date": dates,
        "Open": base - np.random.uniform(0, 1, 200),
        "High": base + np.random.uniform(0, 2, 200),
        "Low": base - np.random.uniform(0, 2, 200),
        "Close": base,
        "Volume": np.random.randint(100_000, 1_000_000, 200),
    })
    df.set_index("Date", inplace=True)

    tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w")
    df.to_csv(tmp.name)
    tmp.close()

    cerebro = bt.Cerebro()
    data = bt.feeds.GenericCSVData(
        dataname=tmp.name,
        dtformat="%Y-%m-%d",
        datetime=0, open=1, high=2, low=3, close=4, volume=5,
        openinterest=-1,
    )
    cerebro.adddata(data)
    cerebro.broker.setcash(100_000)
    cerebro.broker.setcommission(commission=0.001)
    cerebro.addstrategy(strategy_cls, printlog=False, **kwargs)
    return cerebro, tmp.name


class TestSMACrossover(unittest.TestCase):
    # Use small SMA periods so 200 bars of synthetic data generates crossovers
    SMA_KWARGS = {"fast_period": 10, "slow_period": 30}

    def test_strategy_runs(self):
        """Strategy executes without errors."""
        cerebro, tmpfile = _make_cerebro_with_random_data(SMACrossover, **self.SMA_KWARGS)
        try:
            results = cerebro.run()
            self.assertEqual(len(results), 1)
        finally:
            os.unlink(tmpfile)

    def test_strategy_makes_trades(self):
        """Strategy makes at least one trade on synthetic data."""
        cerebro, tmpfile = _make_cerebro_with_random_data(SMACrossover, **self.SMA_KWARGS)
        cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
        try:
            results = cerebro.run()
            trades = results[0].analyzers.trades.get_analysis()
            total = trades.get("total", {}).get("total", 0)
            self.assertGreater(total, 0, "Strategy should make at least one trade")
        finally:
            os.unlink(tmpfile)

    def test_portfolio_value_changes(self):
        """Portfolio value should differ from starting cash after trades."""
        cerebro, tmpfile = _make_cerebro_with_random_data(SMACrossover, **self.SMA_KWARGS)
        try:
            cerebro.run()
            final = cerebro.broker.getvalue()
            # Value should have changed (either up or down)
            self.assertNotAlmostEqual(final, 100_000, places=0)
        finally:
            os.unlink(tmpfile)


class TestSMACrossoverRisk(unittest.TestCase):
    SMA_KWARGS = {"fast_period": 10, "slow_period": 30}

    def test_risk_strategy_runs(self):
        """Risk-managed strategy executes without errors."""
        cerebro, tmpfile = _make_cerebro_with_random_data(SMACrossoverRisk, **self.SMA_KWARGS)
        try:
            results = cerebro.run()
            self.assertEqual(len(results), 1)
        finally:
            os.unlink(tmpfile)


class TestRiskManager(unittest.TestCase):
    def test_drawdown_disables_trading(self):
        rm = RiskManager(max_drawdown_pct=0.10, max_consecutive_losses=99)
        rm.update(100_000)  # Set peak
        allowed = rm.update(89_000)  # >10% drawdown
        self.assertFalse(allowed)
        self.assertTrue(rm.trading_disabled)

    def test_consecutive_losses_disables_trading(self):
        rm = RiskManager(max_drawdown_pct=0.99, max_consecutive_losses=3)
        rm.update(100_000)
        rm.update(100_000, trade_pnl=-100)
        rm.update(100_000, trade_pnl=-100)
        allowed = rm.update(100_000, trade_pnl=-100)
        self.assertFalse(allowed)

    def test_win_resets_consecutive_losses(self):
        rm = RiskManager(max_drawdown_pct=0.99, max_consecutive_losses=3)
        rm.update(100_000)
        rm.update(100_000, trade_pnl=-100)
        rm.update(100_000, trade_pnl=-100)
        rm.update(100_000, trade_pnl=500)  # Win resets counter
        allowed = rm.update(100_000, trade_pnl=-100)
        self.assertTrue(allowed)  # Only 1 consecutive loss now

    def test_reset(self):
        rm = RiskManager(max_drawdown_pct=0.10)
        rm.update(100_000)
        rm.update(80_000)  # Trigger drawdown
        self.assertTrue(rm.trading_disabled)
        rm.reset()
        self.assertFalse(rm.trading_disabled)


class TestRiskBasedSizer(unittest.TestCase):
    def test_sizer_is_used(self):
        """Sizer can be added to cerebro without errors."""
        cerebro, tmpfile = _make_cerebro_with_random_data(
            SMACrossoverRisk, fast_period=10, slow_period=30
        )
        cerebro.addsizer(RiskBasedSizer)
        try:
            results = cerebro.run()
            self.assertEqual(len(results), 1)
        finally:
            os.unlink(tmpfile)


class TestConfigLoader(unittest.TestCase):
    def test_load_default(self):
        from config.loader import load
        cfg = load("default")
        self.assertIn("symbol", cfg)
        self.assertIn("initial_cash", cfg)
        self.assertIn("strategy_params", cfg)
        self.assertIn("ib", cfg)
        self.assertIn("risk", cfg)
        self.assertEqual(cfg["symbol"], "AAPL")

    def test_load_missing_raises(self):
        from config.loader import load
        with self.assertRaises(FileNotFoundError):
            load("nonexistent_config_xyz")

    def test_defaults_merged(self):
        from config.loader import load
        cfg = load("default")
        # Verify nested defaults are present
        self.assertIn("fast_period", cfg["strategy_params"])
        self.assertIn("host", cfg["ib"])
        self.assertIn("max_drawdown_pct", cfg["risk"])


class TestStrategyRegistry(unittest.TestCase):
    def test_get_known_strategy(self):
        import strategies
        cls = strategies.get("sma_crossover")
        self.assertIs(cls, SMACrossover)

    def test_get_unknown_raises(self):
        import strategies
        with self.assertRaises(ValueError):
            strategies.get("nonexistent_strategy")

    def test_registry_has_both_strategies(self):
        import strategies
        self.assertIn("sma_crossover", strategies.REGISTRY)
        self.assertIn("sma_crossover_risk", strategies.REGISTRY)


class TestCandleStore(unittest.TestCase):
    def setUp(self):
        self._tmpfile = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmpfile.close()
        self.db_path = self._tmpfile.name
        from data.db import CandleStore
        self.store = CandleStore(db_path=self.db_path)

    def tearDown(self):
        self.store.close()
        os.unlink(self.db_path)

    def test_upsert_and_load(self):
        """Round-trip: write candles then read them back."""
        import pandas as pd

        candles = [
            # (timestamp_ms, open, high, low, close, volume)
            (1704067200000, 100.0, 105.0, 99.0, 103.0, 1000.0),  # 2024-01-01
            (1704153600000, 103.0, 108.0, 102.0, 107.0, 1500.0),  # 2024-01-02
            (1704240000000, 107.0, 110.0, 106.0, 109.0, 1200.0),  # 2024-01-03
        ]
        self.store.upsert("TEST", "1d", candles)

        df = self.store.load("TEST", "1d", 1704067200000, 1704240000000)
        self.assertEqual(len(df), 3)
        self.assertAlmostEqual(df.iloc[0]["Open"], 100.0)
        self.assertAlmostEqual(df.iloc[2]["Close"], 109.0)

    def test_aggregation_15m_to_1h(self):
        """15-minute candles aggregate correctly to 1-hour bars."""
        # Create 4 x 15m candles that make up one 1h bar
        # 2024-01-02 09:00, 09:15, 09:30, 09:45  (UTC)
        base_ts = 1704186000000  # 2024-01-02 09:00 UTC
        candles = [
            (base_ts,                10.0, 12.0, 9.0,  11.0, 100.0),  # 09:00
            (base_ts + 15*60*1000,   11.0, 14.0, 10.0, 13.0, 200.0),  # 09:15
            (base_ts + 30*60*1000,   13.0, 15.0, 12.0, 14.0, 150.0),  # 09:30
            (base_ts + 45*60*1000,   14.0, 16.0, 13.0, 15.0, 250.0),  # 09:45
        ]
        self.store.upsert("TEST", "15m", candles)

        df = self.store.load("TEST", "1h", base_ts, base_ts + 45*60*1000)
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertAlmostEqual(row["Open"], 10.0)    # first open
        self.assertAlmostEqual(row["High"], 16.0)    # max high
        self.assertAlmostEqual(row["Low"], 9.0)      # min low
        self.assertAlmostEqual(row["Close"], 15.0)   # last close
        self.assertAlmostEqual(row["Volume"], 700.0)  # sum volume

    def test_incremental_update(self):
        """last_timestamp works and upsert with overlap doesn't duplicate."""
        candles_1 = [
            (1704067200000, 100.0, 105.0, 99.0, 103.0, 1000.0),
            (1704153600000, 103.0, 108.0, 102.0, 107.0, 1500.0),
        ]
        self.store.upsert("TEST", "1d", candles_1)
        self.assertEqual(self.store.last_timestamp("TEST", "1d"), 1704153600000)

        # Upsert overlapping + new data
        candles_2 = [
            (1704153600000, 103.0, 109.0, 101.0, 108.0, 1600.0),  # updated
            (1704240000000, 108.0, 112.0, 107.0, 111.0, 1300.0),  # new
        ]
        self.store.upsert("TEST", "1d", candles_2)

        self.assertEqual(self.store.last_timestamp("TEST", "1d"), 1704240000000)

        df = self.store.load("TEST", "1d", 1704067200000, 1704240000000)
        self.assertEqual(len(df), 3)
        # The overlapping candle should have been replaced
        self.assertAlmostEqual(df.iloc[1]["High"], 109.0)

    def test_load_empty(self):
        """Loading from an empty DB returns an empty DataFrame without crashing."""
        df = self.store.load("NONEXISTENT", "1d", 0, 9999999999999)
        self.assertTrue(df.empty)
        self.assertIn("Open", df.columns)


if __name__ == "__main__":
    unittest.main()
