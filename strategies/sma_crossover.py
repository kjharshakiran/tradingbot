"""SMA Crossover Strategy for Backtrader.

Buy when fast SMA crosses above slow SMA.
Sell when fast SMA crosses below slow SMA.
Position sizing is handled by an external Sizer.
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)

# ANSI colors for trade logs
_G = "\033[1;32m"  # green
_R = "\033[1;31m"  # red
_Y = "\033[1;33m"  # yellow
_D = "\033[2m"     # dim
_0 = "\033[0m"     # reset


class SMACrossover(bt.Strategy):
    params = (
        ("fast_period", 10),
        ("slow_period", 30),
        ("printlog", True),
    )

    def __init__(self):
        self.sma_fast = bt.indicators.SMA(
            self.data.close, period=self.p.fast_period
        )
        self.sma_slow = bt.indicators.SMA(
            self.data.close, period=self.p.slow_period
        )
        self.crossover = bt.indicators.CrossOver(self.sma_fast, self.sma_slow)

        # Track pending order so we don't double-up
        self.order = None

    def next(self):
        if self.order:
            return  # Wait for pending order to complete

        if not self.position:
            if self.crossover > 0:  # Fast crosses above slow -> buy
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${self.data.close[0]:.2f}"
                )
        else:
            if self.crossover < 0:  # Fast crosses below slow -> sell
                self.order = self.close()  # Sell entire position
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${self.data.close[0]:.2f}"
                )

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return

        if order.status in [order.Completed]:
            if order.isbuy():
                self._log(
                    f"    {_G}✓ BOUGHT{_0}     "
                    f"{order.executed.size:.0f} shares @ "
                    f"${order.executed.price:.2f}  "
                    f"{_D}(cost: ${order.executed.value:,.2f}, "
                    f"comm: ${order.executed.comm:.2f}){_0}"
                )
            else:
                self._log(
                    f"    {_R}✓ SOLD{_0}       "
                    f"{abs(order.executed.size):.0f} shares @ "
                    f"${order.executed.price:.2f}  "
                    f"{_D}(value: ${abs(order.executed.value):,.2f}, "
                    f"comm: ${order.executed.comm:.2f}){_0}"
                )
        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self._log(f"    {_Y}⚠ Order Canceled/Margin/Rejected{_0}")

        self.order = None

    def notify_trade(self, trade):
        if not trade.isclosed:
            return
        pnl = trade.pnlcomm
        if pnl >= 0:
            color, arrow = _G, "↑"
        else:
            color, arrow = _R, "↓"
        self._log(
            f"    {color}{arrow} CLOSED{_0}     "
            f"P&L: {color}${pnl:+,.2f}{_0}  "
            f"{_D}(gross: ${trade.pnl:+,.2f}){_0}"
        )

    def notify_store(self, msg, *args, **kwargs):
        """Handle IB store messages (used in live/paper trading)."""
        log.info("IB Store: %s", msg)

    def _log(self, text):
        dt = self.datas[0].datetime.date(0)
        msg = f"  {_D}{dt}{_0} {text}"
        if self.p.printlog:
            print(msg)
        log.info(msg)
