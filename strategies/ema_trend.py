"""Triple EMA Trend-Following Strategy.

Institutional-grade trend following used by CTAs worldwide. Enters only
when three exponential moving averages are aligned (fast > medium > slow)
AND the ADX confirms a strong directional trend. Stays out during
choppy, directionless markets that destroy trend systems.

Entry: Fast EMA > Medium EMA > Slow EMA AND ADX > threshold
Exit:  Fast EMA < Medium EMA (short-term trend broken)
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class EMATrend(bt.Strategy):
    params = (
        ("fast_period", 8),
        ("medium_period", 21),
        ("slow_period", 55),
        ("adx_period", 14),
        ("adx_threshold", 20),
        ("printlog", True),
    )

    def __init__(self):
        self.ema_fast = bt.indicators.EMA(
            self.data.close, period=self.p.fast_period
        )
        self.ema_med = bt.indicators.EMA(
            self.data.close, period=self.p.medium_period
        )
        self.ema_slow = bt.indicators.EMA(
            self.data.close, period=self.p.slow_period
        )
        self.adx = bt.indicators.AverageDirectionalMovementIndex(
            self.data, period=self.p.adx_period
        )
        self.order = None

    def next(self):
        if self.order:
            return

        if not self.position:
            # Entry: bullish EMA alignment + strong trend
            if (self.ema_fast[0] > self.ema_med[0] > self.ema_slow[0]
                    and self.adx[0] > self.p.adx_threshold):
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${self.data.close[0]:.2f}  "
                    f"{_D}ADX={self.adx[0]:.1f}{_0}"
                )
        else:
            # Exit: short-term trend broken
            if self.ema_fast[0] < self.ema_med[0]:
                self.order = self.close()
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
        color, arrow = (_G, "↑") if pnl >= 0 else (_R, "↓")
        self._log(
            f"    {color}{arrow} CLOSED{_0}     "
            f"P&L: {color}${pnl:+,.2f}{_0}  "
            f"{_D}(gross: ${trade.pnl:+,.2f}){_0}"
        )

    def notify_store(self, msg, *args, **kwargs):
        log.info("IB Store: %s", msg)

    def _log(self, text):
        dt = self.datas[0].datetime.date(0)
        msg = f"  {_D}{dt}{_0} {text}"
        if self.p.printlog:
            print(msg)
        log.info(msg)
