"""RSI Mean Reversion with ATR Trailing Stop Strategy.

Combines mean reversion entries with dynamic volatility-based risk
management. Buys when RSI signals that oversold conditions are reversing
(crosses back above the oversold threshold). Uses Average True Range to
compute a trailing stop that adapts to market conditions — tight in calm
markets, wide in volatile ones. This prevents getting shaken out of good
trades while still protecting capital on genuine reversals.

Entry: RSI crosses above oversold threshold from below (reversal signal)
Exit:  RSI > overbought OR price falls below ATR trailing stop
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class RSIATRStop(bt.Strategy):
    params = (
        ("rsi_period", 14),
        ("rsi_oversold", 35),
        ("rsi_overbought", 65),
        ("atr_period", 14),
        ("atr_multiplier", 2.5),
        ("printlog", True),
    )

    def __init__(self):
        self.rsi = bt.indicators.RSI(
            self.data.close, period=self.p.rsi_period
        )
        self.atr = bt.indicators.ATR(
            self.data, period=self.p.atr_period
        )
        self.order = None
        self.highest_since_entry = 0

    def next(self):
        if self.order:
            return

        if not self.position:
            # Entry: RSI crosses above oversold from below (reversal confirmed)
            if (self.rsi[-1] < self.p.rsi_oversold
                    and self.rsi[0] >= self.p.rsi_oversold):
                self.order = self.buy()
                self.highest_since_entry = self.data.high[0]
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${self.data.close[0]:.2f}  "
                    f"{_D}RSI={self.rsi[0]:.1f} "
                    f"ATR=${self.atr[0]:.2f}{_0}"
                )
        else:
            # Update trailing high-water mark
            self.highest_since_entry = max(
                self.highest_since_entry, self.data.high[0]
            )
            stop_level = (
                self.highest_since_entry - self.atr[0] * self.p.atr_multiplier
            )

            # Exit: RSI overbought (profit target)
            if self.rsi[0] > self.p.rsi_overbought:
                self.order = self.close()
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${self.data.close[0]:.2f}  "
                    f"{_D}(RSI={self.rsi[0]:.1f} overbought){_0}"
                )
            # Exit: ATR trailing stop hit (risk management)
            elif self.data.close[0] < stop_level:
                self.order = self.close()
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${self.data.close[0]:.2f}  "
                    f"{_D}(ATR stop=${stop_level:.2f}){_0}"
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
