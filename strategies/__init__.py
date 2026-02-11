"""Strategy registry — maps short names to strategy classes."""

from strategies.sma_crossover import SMACrossover
from strategies.sma_crossover_risk import SMACrossoverRisk
from strategies.ema_trend import EMATrend
from strategies.bb_reversion import BBReversion
from strategies.donchian_breakout import DonchianBreakout
from strategies.macd_trend import MACDTrend
from strategies.rsi_atr import RSIATRStop
from strategies.svmkr import SVMKR
from strategies.woodies import WoodiesCCI

REGISTRY = {
    "sma_crossover": SMACrossover,
    "sma_crossover_risk": SMACrossoverRisk,
    "ema_trend": EMATrend,
    "bb_reversion": BBReversion,
    "donchian_breakout": DonchianBreakout,
    "macd_trend": MACDTrend,
    "rsi_atr": RSIATRStop,
    "svmkr": SVMKR,
    "woodies": WoodiesCCI,
}


def get(name: str):
    """Look up a strategy class by name. Raises ValueError if unknown."""
    cls = REGISTRY.get(name)
    if cls is None:
        available = ", ".join(sorted(REGISTRY))
        raise ValueError(f"Unknown strategy '{name}'. Available: {available}")
    return cls
