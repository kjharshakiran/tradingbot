"""SVMKR Strategy — UT Bot ATR Trailing Stop + Hull Moving Average.

Port of the SVMKR_UT_HMA_ORB Pine Script. Combines two systems:

1. UT Bot: An adaptive trailing stop based on ATR. The stop ratchets up
   in uptrends (never moves down) and ratchets down in downtrends (never
   moves up). Buy fires when price crosses above the stop; sell when it
   crosses below. The 'key' multiplier controls sensitivity — lower = tighter.

2. Hull Moving Average (HMA): A fast, low-lag moving average that reacts
   to price changes much faster than SMA/EMA of the same period. Used as
   a trend filter — only enter longs when HMA is rising.

Note: The ORB (Open Range Breakout) component from the original Pine Script
is intraday-specific and not applicable to daily timeframe backtesting.

Entry: Price crosses above UT trailing stop AND HMA is rising
Exit:  Price crosses below UT trailing stop
"""

import logging
import math

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class SVMKR(bt.Strategy):
    params = (
        ("ut_key", 2),             # UT Bot sensitivity (key * ATR = trailing distance)
        ("ut_atr_period", 1),      # ATR period for trailing stop (1 = True Range)
        ("hma_period", 31),        # Hull Moving Average period
        ("use_hma_filter", True),  # Use HMA rising as trend filter for entries
        ("printlog", True),
    )

    def __init__(self):
        # ATR for UT Bot trailing stop
        self.atr = bt.indicators.ATR(self.data, period=self.p.ut_atr_period)

        # Hull Moving Average: WMA(2*WMA(close, n/2) - WMA(close, n), sqrt(n))
        half_p = max(2, int(round(self.p.hma_period / 2)))
        sqrt_p = max(2, int(round(math.sqrt(self.p.hma_period))))
        wma_half = bt.indicators.WMA(self.data.close, period=half_p)
        wma_full = bt.indicators.WMA(self.data.close, period=self.p.hma_period)
        hma_diff = 2 * wma_half - wma_full
        self.hma = bt.indicators.WMA(hma_diff, period=sqrt_p)

        # UT Bot state (computed bar-by-bar in next())
        self.trailing_stop = 0.0
        self.prev_stop = 0.0
        self.order = None

    def next(self):
        # ── Compute UT Bot ATR trailing stop ──
        nloss = self.p.ut_key * self.atr[0]
        close = self.data.close[0]
        prev_close = self.data.close[-1]
        prev_stop = self.trailing_stop

        if close > prev_stop and prev_close > prev_stop:
            new_stop = max(prev_stop, close - nloss)
        elif close < prev_stop and prev_close < prev_stop:
            new_stop = min(prev_stop, close + nloss)
        elif close > prev_stop:
            new_stop = close - nloss
        else:
            new_stop = close + nloss

        # ── Crossover detection (matches Pine Script logic) ──
        # buy:  price crosses above trailing stop
        # sell: price crosses below trailing stop
        buy_signal = close > new_stop and prev_close <= prev_stop
        sell_signal = close < new_stop and prev_close >= prev_stop

        # Store for next bar
        self.prev_stop = prev_stop
        self.trailing_stop = new_stop

        # ── HMA trend filter ──
        hma_rising = self.hma[0] > self.hma[-1]

        if self.order:
            return

        if not self.position:
            if buy_signal and (not self.p.use_hma_filter or hma_rising):
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${close:.2f}  "
                    f"{_D}UT_stop=${new_stop:.2f} "
                    f"HMA={'▲' if hma_rising else '▼'}{_0}"
                )
        else:
            if sell_signal:
                self.order = self.close()
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${close:.2f}  "
                    f"{_D}UT_stop=${new_stop:.2f}{_0}"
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
