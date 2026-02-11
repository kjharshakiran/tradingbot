"""Risk-based position sizer for Backtrader.

Sizes positions as a percentage of portfolio value, with a hard cap.
"""

import logging

import backtrader_next as bt

log = logging.getLogger(__name__)


class RiskBasedSizer(bt.Sizer):
    """Size positions as a fixed % of current portfolio value."""

    params = (
        ("risk_pct", 0.10),
    )

    def _getsizing(self, comminfo, cash, data, isbuy):
        position = self.broker.getposition(data)
        if position.size:
            # Closing an existing position — return full size
            return position.size

        # Calculate max capital to allocate
        portfolio_value = self.broker.getvalue()
        max_allocation = portfolio_value * self.p.risk_pct

        # Convert to number of shares (whole shares only)
        price = data.close[0]
        if price <= 0:
            return 0

        size = int(max_allocation / price)
        log.info(
            "Sizing: portfolio=$%.2f, allocation=$%.2f, price=$%.2f, shares=%d",
            portfolio_value, max_allocation, price, size,
        )
        return size
