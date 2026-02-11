"""Position sizers for the engine layer."""

import backtrader_next as bt


class AllInSizer(bt.Sizer):
    """Use 100% of available cash for each trade."""

    def _getsizing(self, comminfo, cash, data, isbuy):
        if not isbuy:
            return self.broker.getposition(data).size
        price = data.close[0]
        commission_rate = comminfo.p.commission
        return int(cash / (price * (1 + commission_rate)))
