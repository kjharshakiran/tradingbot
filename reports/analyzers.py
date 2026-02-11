"""Custom Backtrader analyzers for the visual dashboard."""

import backtrader_next as bt


class TradeList(bt.Analyzer):
    """Records every closed trade with full details for charting.

    We track opening size/price via the strategy's position and order
    notifications, then capture closing details when the trade closes.
    """

    def __init__(self):
        self.trades = []
        # Map trade ref -> opening info (captured before trade.size goes to 0)
        self._open_info = {}

    def notify_trade(self, trade):
        if trade.isopen and trade.justopened:
            # Capture entry info while the trade is still open
            self._open_info[trade.ref] = {
                "size": abs(trade.size),
                "entry_price": trade.price,
            }

        if trade.isclosed:
            entry = self._open_info.pop(trade.ref, {})
            entry_price = entry.get("entry_price", trade.price)
            size = entry.get("size", 0)

            # Calculate exit price from entry price and gross PnL
            if size > 0:
                exit_price = entry_price + (trade.pnl / size)
            else:
                exit_price = entry_price

            self.trades.append({
                "entry_date": bt.num2date(trade.dtopen),
                "exit_date": bt.num2date(trade.dtclose),
                "size": size,
                "entry_price": entry_price,
                "exit_price": exit_price,
                "pnl_gross": trade.pnl,
                "pnl_net": trade.pnlcomm,
                "commission": trade.commission,
            })

    def get_analysis(self):
        return self.trades


class EquityCurve(bt.Analyzer):
    """Records portfolio value and close price at each bar."""

    def __init__(self):
        self.dates = []
        self.equity = []
        self.closes = []

    def next(self):
        self.dates.append(self.datas[0].datetime.datetime(0))
        self.equity.append(self.strategy.broker.getvalue())
        self.closes.append(self.datas[0].close[0])

    def get_analysis(self):
        return {"dates": self.dates, "equity": self.equity, "closes": self.closes}
