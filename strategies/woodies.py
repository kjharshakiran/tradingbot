"""Woodies CCI Strategy — Pivot Points + LSMA Crossover.

Port of the Enhanced Woodies CCI with Pivot Points Pine Script. The actual
trading signals use:

1. Pivot Points: Classic floor pivots (PP, R2) computed from previous bar's
   high/low/close. When trading daily bars with daily pivot timeframe, this
   uses the prior day's data.

2. LSMA (Least Squares Moving Average): Linear regression endpoint — a
   low-lag moving average that fits a straight line through the last N
   closes and reads the value at the current bar.

Entry: Pivot Point (PP) crosses above LSMA
Exit:  EMA(R2, 3) crosses below EMA(LSMA, 3)
"""

import logging

import numpy as np

import backtrader_next as bt

log = logging.getLogger(__name__)

_G = "\033[1;32m"
_R = "\033[1;31m"
_Y = "\033[1;33m"
_D = "\033[2m"
_0 = "\033[0m"


class WoodiesCCI(bt.Strategy):
    params = (
        ("lsma_length", 25),  # LSMA (Linear Regression) period
        ("ema_smooth", 3),    # EMA smoothing period for sell signal
        ("printlog", True),
    )

    def __init__(self):
        self.order = None
        # Crossover state — previous bar's values
        self._prev_pp = None
        self._prev_lsma = None
        self._prev_ema_r2 = None
        self._prev_ema_lsma = None
        # EMA accumulators for sell signal
        self._ema_r2 = None
        self._ema_lsma = None
        self._bar_count = 0

    def next(self):
        self._bar_count += 1

        # Need lsma_length bars of close data plus 1 previous bar for pivots
        if self._bar_count < self.p.lsma_length + 1:
            return

        # ── Pivot Points from previous bar's HLC ──────────────
        prev_h = self.data.high[-1]
        prev_l = self.data.low[-1]
        prev_c = self.data.close[-1]
        pp = (prev_h + prev_l + prev_c) / 3.0
        r2 = pp + (prev_h - prev_l)

        # ── LSMA (linear regression endpoint) ─────────────────
        closes = np.array(
            [self.data.close[-(self.p.lsma_length - 1 - i)] for i in range(self.p.lsma_length)]
        )
        x = np.arange(self.p.lsma_length)
        coeffs = np.polyfit(x, closes, 1)
        lsma = coeffs[0] * (self.p.lsma_length - 1) + coeffs[1]

        # ── EMA smoothing of R2 and LSMA for sell signal ──────
        alpha = 2.0 / (self.p.ema_smooth + 1)
        if self._ema_r2 is None:
            self._ema_r2 = r2
            self._ema_lsma = lsma
        else:
            self._ema_r2 = alpha * r2 + (1 - alpha) * self._ema_r2
            self._ema_lsma = alpha * lsma + (1 - alpha) * self._ema_lsma

        # ── Crossover detection ───────────────────────────────
        buy_signal = False
        sell_signal = False

        if self._prev_pp is not None:
            # PP crosses above LSMA
            buy_signal = pp > lsma and self._prev_pp <= self._prev_lsma
            # EMA(R2,3) crosses below EMA(LSMA,3)
            sell_signal = (
                self._ema_r2 < self._ema_lsma
                and self._prev_ema_r2 >= self._prev_ema_lsma
            )

        # Store for next bar's crossover check
        self._prev_pp = pp
        self._prev_lsma = lsma
        self._prev_ema_r2 = self._ema_r2
        self._prev_ema_lsma = self._ema_lsma

        if self.order:
            return

        close = self.data.close[0]

        if not self.position:
            if buy_signal:
                self.order = self.buy()
                self._log(
                    f"  {_G}▲ BUY CREATE{_0}  "
                    f"@ ${close:.2f}  "
                    f"{_D}PP=${pp:.2f} LSMA=${lsma:.2f}{_0}"
                )
        else:
            if sell_signal:
                self.order = self.close()
                self._log(
                    f"  {_R}▼ SELL CREATE{_0} "
                    f"{self.position.size} shares @ ${close:.2f}  "
                    f"{_D}EMA_R2=${self._ema_r2:.2f} "
                    f"EMA_LSMA={self._ema_lsma:.2f}{_0}"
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
