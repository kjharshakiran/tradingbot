"""TOML config loader with defaults merging."""

import os
import tomllib

_CONFIGS_DIR = os.path.join(os.path.dirname(__file__), "..", "configs")

_DEFAULTS = {
    "symbol": "AAPL",
    "timeframe": "1d",
    "start_date": "2020-01-01",
    "end_date": "2026-02-05",
    "initial_cash": 1000.0,
    "commission": 0.01,
    "strategy_params": {
        "fast_period": 30,
        "slow_period": 50,
    },
    "ib": {
        "host": "127.0.0.1",
        "paper_port": 7497,
        "live_port": 7496,
        "client_id": 1,
    },
    "risk": {
        "max_drawdown_pct": 0.20,
        "max_consecutive_losses": 5,
        "risk_per_trade_pct": 0.10,
    },
}

_REQUIRED = ["symbol", "timeframe", "start_date", "end_date", "initial_cash", "commission"]


def _deep_merge(base: dict, override: dict) -> dict:
    """Merge *override* into *base*, recursing into nested dicts."""
    merged = base.copy()
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load(name: str = "default") -> dict:
    """Load a config profile by name.

    Reads ``configs/{name}.toml``, merges with built-in defaults, and
    validates that required fields exist.  Returns a plain dict.
    """
    path = os.path.join(_CONFIGS_DIR, f"{name}.toml")
    if not os.path.isfile(path):
        available = [
            f.removesuffix(".toml")
            for f in sorted(os.listdir(_CONFIGS_DIR))
            if f.endswith(".toml")
        ]
        raise FileNotFoundError(
            f"Config '{name}' not found at {path}\n"
            f"Available configs: {', '.join(available) or '(none)'}"
        )

    with open(path, "rb") as f:
        user = tomllib.load(f)

    config = _deep_merge(_DEFAULTS, user)

    missing = [k for k in _REQUIRED if k not in config]
    if missing:
        raise ValueError(f"Config '{name}' missing required fields: {', '.join(missing)}")

    # Derived convenience field: IB contract string
    config.setdefault("ib_contract", f"{config['symbol']}-STK-SMART-USD")

    return config
