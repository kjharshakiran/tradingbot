"""IB Store using ib_insync (replaces legacy bt.stores.IBStore).

Provides IBStoreInsync which wraps ib_insync to create backtrader-compatible
data feeds and a broker for live / paper trading.
"""

import logging
import threading
import time
from datetime import datetime, timedelta

import backtrader_next as bt
from ib_insync import IB, Contract, MarketOrder, Stock, util

log = logging.getLogger(__name__)


class IBDataInsync(bt.DataBase):
    """Live streaming data feed using ib_insync."""

    params = (
        ("ib", None),         # IB connection instance
        ("contract", None),   # ib_insync Contract object
        ("barsize", "1 min"), # Bar size for historical + live bars
        ("what", "TRADES"),   # Data type
        ("backfill_days", 1), # Days of historical data to pre-fill
    )

    def __init__(self):
        super().__init__()
        self._bars = []
        self._idx = 0
        self._live = False
        self._stopped = False

    def start(self):
        super().start()
        ib = self.p.ib
        contract = self.p.contract

        # Qualify the contract
        ib.qualifyContracts(contract)

        # Get historical bars for backfill
        end = datetime.now()
        duration = f"{self.p.backfill_days} D"
        bars = ib.reqHistoricalData(
            contract, endDateTime="", durationStr=duration,
            barSizeSetting=self.p.barsize, whatToShow=self.p.what,
            useRTH=True, formatDate=1,
        )
        self._bars = list(bars)
        self._idx = 0
        log.info("Backfilled %d bars for %s", len(self._bars), contract.symbol)

        # Subscribe to live updates
        ib.reqRealTimeBars(contract, 5, self.p.what, useRTH=True)
        ib.pendingTickersEvent += self._on_live_bar

    def _on_live_bar(self, tickers):
        # Real-time bars come as pending tickers — aggregate into our feed
        self._live = True

    def _load(self):
        if self._stopped:
            return False

        if self._idx < len(self._bars):
            bar = self._bars[self._idx]
            self._idx += 1

            self.lines.datetime[0] = bt.date2num(bar.date)
            self.lines.open[0] = bar.open
            self.lines.high[0] = bar.high
            self.lines.low[0] = bar.low
            self.lines.close[0] = bar.close
            self.lines.volume[0] = bar.volume
            self.lines.openinterest[0] = 0
            return True

        # In live mode, wait for new bars
        if self._live:
            ib = self.p.ib
            try:
                ib.sleep(1)
                bars = ib.reqHistoricalData(
                    self.p.contract, endDateTime="", durationStr="60 S",
                    barSizeSetting=self.p.barsize, whatToShow=self.p.what,
                    useRTH=True, formatDate=1,
                )
                if bars:
                    bar = bars[-1]
                    self.lines.datetime[0] = bt.date2num(bar.date)
                    self.lines.open[0] = bar.open
                    self.lines.high[0] = bar.high
                    self.lines.low[0] = bar.low
                    self.lines.close[0] = bar.close
                    self.lines.volume[0] = bar.volume
                    self.lines.openinterest[0] = 0
                    return True
            except Exception:
                log.exception("Error fetching live bar")

        return False  # No more data

    def stop(self):
        self._stopped = True
        super().stop()


class IBBrokerInsync(bt.brokers.BackBroker):
    """Broker that routes orders through IB via ib_insync."""

    params = (
        ("ib", None),       # IB connection instance
        ("contract", None), # ib_insync Contract object
    )

    def __init__(self, **kwargs):
        super().__init__()
        self._ib = kwargs.get("ib")
        self._contract = kwargs.get("contract")
        self._order_map = {}

    def _execute(self, order, dt=None, price=None):
        """Override to route orders to IB."""
        if self._ib is None or self._contract is None:
            return super()._execute(order, dt, price)

        try:
            size = abs(order.size)
            if order.isbuy():
                ib_order = MarketOrder("BUY", size)
            else:
                ib_order = MarketOrder("SELL", size)

            trade = self._ib.placeOrder(self._contract, ib_order)
            self._order_map[order.ref] = trade
            log.info("IB order placed: %s %d %s",
                     "BUY" if order.isbuy() else "SELL", size,
                     self._contract.symbol)
        except Exception:
            log.exception("Failed to place IB order")

        return super()._execute(order, dt, price)


class IBStoreInsync:
    """Drop-in replacement for bt.stores.IBStore using ib_insync."""

    def __init__(self, host="127.0.0.1", port=7497, clientId=1):
        self.host = host
        self.port = port
        self.clientId = clientId
        self._ib = IB()
        self._contract = None
        self._connect()

    def _connect(self):
        log.info("Connecting via ib_insync to %s:%s (clientId=%d)",
                 self.host, self.port, self.clientId)
        try:
            self._ib.connect(self.host, self.port, clientId=self.clientId)
        except ConnectionRefusedError:
            raise ConnectionRefusedError(
                f"Cannot connect to IB on {self.host}:{self.port}. "
                f"Make sure TWS or IB Gateway is running and API connections "
                f"are enabled (Edit > Global Configuration > API > Settings)."
            )
        log.info("Connected to IB")

    def getbroker(self):
        return IBBrokerInsync(ib=self._ib, contract=self._contract)

    def getdata(self, dataname="", **kwargs):
        """Parse contract string and return live data feed.

        dataname format: SYMBOL-SECTYPE-EXCHANGE-CURRENCY
        e.g. AAPL-STK-SMART-USD
        """
        parts = dataname.split("-")
        if len(parts) >= 4:
            symbol, sectype, exchange, currency = parts[0], parts[1], parts[2], parts[3]
        else:
            symbol = parts[0] if parts else dataname
            sectype, exchange, currency = "STK", "SMART", "USD"

        contract = Stock(symbol, exchange, currency)
        self._ib.qualifyContracts(contract)
        self._contract = contract

        return IBDataInsync(ib=self._ib, contract=contract, **kwargs)

    def disconnect(self):
        if self._ib.isConnected():
            self._ib.disconnect()
