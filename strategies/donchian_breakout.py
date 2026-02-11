"""Donchian Channel Breakout Strategy (Turtle Trading).

The strategy that made Richard Dennis's Turtle Traders famous. Buys when
price breaks above the N-period highest high, signaling a momentum
breakout. Exits when price falls below the M-period lowest low, acting
as a trailing channel stop. Using M < N creates asymmetric entry/exit
that locks in profits faster than it enters positions.

Entry: Close > Highest High of previous N bars (breakout)
Exit:  Close < Lowest Low of previous M bars (channel stop)
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class DonchianBreakout(bt.Strategy):
    params = (
        ("entry_period", 20),
        ("exit_period", 10),
        ("printlog", True),
    )

    def __init__(self):
        self.highest = bt.indicators.Highest(
            self.data.high, period=self.p.entry_period
        )
        self.lowest = bt.indicators.Lowest(
            self.data.low, period=self.p.exit_period
        )
        self.order = None

    def next(self):
        if self.order:
            return

        if not self.position:
            # Entry: breakout above N-period high (use previous bar's channel)
            if self.data.close[0] > self.highest[-1]:
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${self.data.close[0]:.2f}  "
                    f"{_D}broke {self.p.entry_period}d high "
                    f"${self.highest[-1]:.2f}{_0}"
                )
        else:
            # Exit: breakdown below M-period low (use previous bar's channel)
            if self.data.close[0] < self.lowest[-1]:
                self.order = self.close()
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${self.data.close[0]:.2f}  "
                    f"{_D}broke {self.p.exit_period}d low "
                    f"${self.lowest[-1]:.2f}{_0}"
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
