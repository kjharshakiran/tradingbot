"""Generic paper trade runner."""

import logging

import backtrader_next as bt

from config.logging_config import setup_logging
from engine.ib_store import IBStoreInsync
from engine.sizers import AllInSizer

log = logging.getLogger(__name__)


def run(config: dict, strategy_class, strategy_name: str = ""):
    """Run paper trading via Interactive Brokers."""
    setup_logging()

    ib_cfg = config["ib"]
    ib_contract = config.get("ib_contract", f"{config['symbol']}-STK-SMART-USD")

    log.info("Connecting to IB paper account at %s:%s", ib_cfg["host"], ib_cfg["paper_port"])

    cerebro = bt.Cerebro()

    # IB Store — connects to TWS / IB Gateway via ib_insync
    try:
        ibstore = IBStoreInsync(
            host=ib_cfg["host"],
            port=ib_cfg["paper_port"],
            clientId=ib_cfg["client_id"],
        )
    except ConnectionRefusedError as e:
        log.error(str(e))
        return

    # Use IB as the broker (orders go to IB paper account)
    cerebro.setbroker(ibstore.getbroker())

    # Use IB as the data feed (live market data)
    data = ibstore.getdata(dataname=ib_contract)
    cerebro.adddata(data)

    # Add strategy with config params
    cerebro.addstrategy(strategy_class, **config.get("strategy_params", {}))

    # Add AllInSizer
    cerebro.addsizer(AllInSizer)

    params = config.get("strategy_params", {})
    log.info("Starting paper trading — %s | %s | params=%s", ib_contract, strategy_name, params)
    log.info("Press Ctrl+C to stop")

    # This blocks — runs continuously until interrupted
    try:
        cerebro.run()
    except KeyboardInterrupt:
        log.info("Shutting down paper trading...")
    finally:
        ibstore.disconnect()
