"""SMA Crossover Strategy with integrated risk management (Phase 3).

Extends the base SMA crossover with:
- RiskManager checks before every trade
- Auto-closes positions when risk limits are breached
- Notification hooks for trade/risk events
"""

import logging

import backtrader_next as bt

from risk.risk_manager import RiskManager

log = logging.getLogger(__name__)


class SMACrossoverRisk(bt.Strategy):
    params = (
        ("fast_period", 10),
        ("slow_period", 30),
        ("printlog", True),
        ("notifier", None),  # notifications.notifier.Notifier instance
        ("max_drawdown_pct", 0.20),
        ("max_consecutive_losses", 5),
    )

    def __init__(self):
        self.sma_fast = bt.indicators.SMA(
            self.data.close, period=self.p.fast_period
        )
        self.sma_slow = bt.indicators.SMA(
            self.data.close, period=self.p.slow_period
        )
        self.crossover = bt.indicators.CrossOver(self.sma_fast, self.sma_slow)

        self.order = None
        self.risk = RiskManager(
            max_drawdown_pct=self.p.max_drawdown_pct,
            max_consecutive_losses=self.p.max_consecutive_losses,
        )

    def next(self):
        # Update risk manager with current portfolio value
        portfolio_value = self.broker.getvalue()
        self.risk.update(portfolio_value)

        if self.order:
            return

        # If risk is breached, close any open position and stop
        if not self.risk.is_allowed():
            if self.position:
                log.warning("Risk limit hit — closing position")
                self.order = self.close()
                self._send_notification(
                    f"RISK BREACH — Closing position. Reason: {self.risk.disable_reason}"
                )
            return

        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
                self._log(f"BUY CREATE @ {self.data.close[0]:.2f}")
        else:
            if self.crossover < 0:
                self.order = self.sell()
                self._log(f"SELL CREATE @ {self.data.close[0]:.2f}")

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return

        if order.status in [order.Completed]:
            if order.isbuy():
                msg = (
                    f"BUY EXECUTED @ {order.executed.price:.2f}, "
                    f"Cost: {order.executed.value:.2f}, "
                    f"Comm: {order.executed.comm:.2f}"
                )
            else:
                msg = (
                    f"SELL EXECUTED @ {order.executed.price:.2f}, "
                    f"Cost: {order.executed.value:.2f}, "
                    f"Comm: {order.executed.comm:.2f}"
                )
            self._log(msg)
            self._send_notification(msg)
        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            msg = f"Order Canceled/Margin/Rejected: {order.status}"
            self._log(msg)
            self._send_notification(msg)

        self.order = None

    def notify_trade(self, trade):
        if not trade.isclosed:
            return

        # Update risk manager with trade P&L
        self.risk.update(self.broker.getvalue(), trade_pnl=trade.pnlcomm)

        msg = f"TRADE PROFIT — Gross: {trade.pnl:.2f}, Net: {trade.pnlcomm:.2f}"
        self._log(msg)
        self._send_notification(msg)

    def notify_store(self, msg, *args, **kwargs):
        log.info("IB Store: %s", msg)

    def _log(self, text):
        dt = self.datas[0].datetime.date(0)
        msg = f"[{dt}] {text}"
        if self.p.printlog:
            print(msg)
        log.info(msg)

    def _send_notification(self, text):
        if self.p.notifier:
            self.p.notifier.send(text)
