"""Generic live trade runner."""

import logging
import sys

import backtrader_next as bt

from config.logging_config import setup_logging
from engine.ib_store import IBStoreInsync
from notifications.notifier import Notifier
from risk.position_sizer import RiskBasedSizer

log = logging.getLogger(__name__)


def _confirm(config: dict, strategy_name: str) -> bool:
    """Require explicit confirmation before live trading."""
    ib_cfg = config["ib"]
    ib_contract = config.get("ib_contract", f"{config['symbol']}-STK-SMART-USD")
    params = config.get("strategy_params", {})

    print("\n" + "!" * 60)
    print("WARNING: You are about to start LIVE TRADING with REAL MONEY.")
    print("!" * 60)
    print(f"\n  Strategy: {strategy_name}")
    print(f"  Params:   {params}")
    print(f"  Contract: {ib_contract}")
    print(f"  IB Port:  {ib_cfg['live_port']} (LIVE)")
    print('\nType "YES I UNDERSTAND" to proceed, or anything else to abort: ')

    response = input("> ").strip()
    return response == "YES I UNDERSTAND"


def run(config: dict, strategy_class, strategy_name: str = ""):
    """Run live trading via Interactive Brokers."""
    setup_logging()

    if not _confirm(config, strategy_name):
        print("Aborted. No trades were placed.")
        sys.exit(0)

    notifier = Notifier()
    notifier.send("Live trading bot starting up")

    ib_cfg = config["ib"]
    ib_contract = config.get("ib_contract", f"{config['symbol']}-STK-SMART-USD")
    risk_cfg = config.get("risk", {})

    log.info("Connecting to IB LIVE account at %s:%s", ib_cfg["host"], ib_cfg["live_port"])

    cerebro = bt.Cerebro()

    # IB Store — connects to TWS / IB Gateway via ib_insync (LIVE)
    try:
        ibstore = IBStoreInsync(
            host=ib_cfg["host"],
            port=ib_cfg["live_port"],
            clientId=ib_cfg["client_id"],
        )
    except ConnectionRefusedError as e:
        log.error(str(e))
        notifier.send(f"Failed to connect to IB: {e}")
        return

    # Use IB as the broker
    cerebro.setbroker(ibstore.getbroker())

    # Use IB as the data feed
    data = ibstore.getdata(dataname=ib_contract)
    cerebro.adddata(data)

    # Build strategy kwargs from config
    strat_kwargs = dict(config.get("strategy_params", {}))
    strat_kwargs["notifier"] = notifier
    if "max_drawdown_pct" in risk_cfg:
        strat_kwargs["max_drawdown_pct"] = risk_cfg["max_drawdown_pct"]
    if "max_consecutive_losses" in risk_cfg:
        strat_kwargs["max_consecutive_losses"] = risk_cfg["max_consecutive_losses"]

    cerebro.addstrategy(strategy_class, **strat_kwargs)

    # Risk-based position sizing
    cerebro.addsizer(
        RiskBasedSizer,
        risk_pct=risk_cfg.get("risk_per_trade_pct", 0.10),
    )

    params = config.get("strategy_params", {})
    log.info("Starting LIVE trading — %s | %s | params=%s", ib_contract, strategy_name, params)
    log.info("Press Ctrl+C to stop")

    notifier.send(
        f"Live trading started: {ib_contract} | strategy={strategy_name} params={params}"
    )

    try:
        cerebro.run()
    except KeyboardInterrupt:
        log.info("Shutting down...")
        notifier.send("Live trading bot stopped by user")
    except Exception:
        log.exception("Unexpected error")
        notifier.send("Live trading bot crashed — check logs!")
        raise
    finally:
        ibstore.disconnect()
