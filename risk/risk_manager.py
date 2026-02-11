"""Portfolio risk manager.

Monitors drawdown and consecutive losses. Disables trading when limits are
breached.
"""

import logging

log = logging.getLogger(__name__)


class RiskManager:
    def __init__(
        self,
        max_drawdown_pct: float = 0.20,
        max_consecutive_losses: int = 5,
    ):
        self.max_drawdown_pct = max_drawdown_pct
        self.max_consecutive_losses = max_consecutive_losses

        self.peak_value = 0.0
        self.consecutive_losses = 0
        self.trading_disabled = False
        self.disable_reason = ""

    def update(self, portfolio_value: float, trade_pnl: float | None = None):
        """Call after every bar / trade. Returns True if trading is allowed."""
        # Track high-water mark
        if portfolio_value > self.peak_value:
            self.peak_value = portfolio_value

        # Check drawdown
        if self.peak_value > 0:
            drawdown = (self.peak_value - portfolio_value) / self.peak_value
            if drawdown >= self.max_drawdown_pct:
                self._disable(
                    f"Max drawdown breached: {drawdown:.1%} >= {self.max_drawdown_pct:.1%}"
                )

        # Check consecutive losses
        if trade_pnl is not None:
            if trade_pnl < 0:
                self.consecutive_losses += 1
                if self.consecutive_losses >= self.max_consecutive_losses:
                    self._disable(
                        f"Consecutive loss limit: {self.consecutive_losses} "
                        f">= {self.max_consecutive_losses}"
                    )
            else:
                self.consecutive_losses = 0

        return not self.trading_disabled

    def is_allowed(self) -> bool:
        return not self.trading_disabled

    def _disable(self, reason: str):
        if not self.trading_disabled:
            self.trading_disabled = True
            self.disable_reason = reason
            log.critical("TRADING DISABLED — %s", reason)

    def reset(self):
        """Reset risk state (use with caution)."""
        self.peak_value = 0.0
        self.consecutive_losses = 0
        self.trading_disabled = False
        self.disable_reason = ""
        log.warning("Risk manager reset")
