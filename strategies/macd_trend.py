"""MACD Momentum Strategy.

Uses Moving Average Convergence Divergence to capture momentum shifts.
The MACD line crossing above the signal line indicates bullish momentum
building; crossing below indicates bearish. One of the most widely used
indicators in professional trading for its ability to identify trend
changes early while filtering noise.

Entry: MACD line crosses above Signal line (bullish momentum shift)
Exit:  MACD line crosses below Signal line (bearish momentum shift)
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class MACDTrend(bt.Strategy):
    params = (
        ("macd_fast", 12),
        ("macd_slow", 26),
        ("macd_signal", 9),
        ("printlog", True),
    )

    def __init__(self):
        self.macd = bt.indicators.MACD(
            self.data.close,
            period_me1=self.p.macd_fast,
            period_me2=self.p.macd_slow,
            period_signal=self.p.macd_signal,
        )
        self.cross = bt.indicators.CrossOver(
            self.macd.macd, self.macd.signal
        )
        self.order = None

    def next(self):
        if self.order:
            return

        if not self.position:
            if self.cross[0] > 0:  # MACD crosses above signal
                histo = self.macd.macd[0] - self.macd.signal[0]
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${self.data.close[0]:.2f}  "
                    f"{_D}MACD={self.macd.macd[0]:.3f} "
                    f"histo={histo:.3f}{_0}"
                )
        else:
            if self.cross[0] < 0:  # MACD crosses below signal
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
