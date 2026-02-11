"""Generic backtest runner."""

import backtrader_next as bt

from data.download_data import download
from engine.sizers import AllInSizer
from reports.analyzers import EquityCurve, TradeList
from reports.console import print_header, print_results
from reports.dashboard import generate as generate_dashboard


def run(config: dict, strategy_class, strategy_name: str = "", quiet: bool = False):
    """Run a backtest. Returns the strategy instance with analyzer results."""
    # 1. Download data
    csv_path, dtfmt = download(
        config["symbol"],
        config["start_date"],
        config["end_date"],
        config["timeframe"],
        cache_dir=config.get("data_cache_dir", "data/cache"),
    )

    # 2. Setup cerebro + GenericCSVData
    cerebro = bt.Cerebro()

    # Map config timeframe to backtrader timeframe + compression
    _tf_map = {
        "15m": (bt.TimeFrame.Minutes, 15),
        "30m": (bt.TimeFrame.Minutes, 30),
        "1h":  (bt.TimeFrame.Minutes, 60),
        "4h":  (bt.TimeFrame.Minutes, 240),
        "1d":  (bt.TimeFrame.Days, 1),
        "1wk": (bt.TimeFrame.Weeks, 1),
    }
    bt_tf, bt_comp = _tf_map.get(config["timeframe"], (bt.TimeFrame.Days, 1))

    data = bt.feeds.GenericCSVData(
        dataname=csv_path,
        dtformat=dtfmt,
        datetime=0,
        open=1,
        high=2,
        low=3,
        close=4,
        volume=5,
        openinterest=-1,
        timeframe=bt_tf,
        compression=bt_comp,
    )
    cerebro.adddata(data)

    # 3. Add strategy with config params (filter to only params the strategy accepts,
    #    since the config loader deep-merges defaults that may not apply)
    strat_params = {
        k: v for k, v in config.get("strategy_params", {}).items()
        if hasattr(strategy_class.params, k)
    }
    if quiet and hasattr(strategy_class.params, "printlog"):
        strat_params["printlog"] = False
    cerebro.addstrategy(strategy_class, **strat_params)

    # 4. Set broker cash/commission
    cerebro.broker.setcash(config["initial_cash"])
    cerebro.broker.setcommission(commission=config["commission"])

    # 5. Add AllInSizer
    cerebro.addsizer(AllInSizer)

    # 6. Add standard + custom analyzers
    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.01)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
    cerebro.addanalyzer(bt.analyzers.Returns, _name="returns")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
    cerebro.addanalyzer(TradeList, _name="tradelist")
    cerebro.addanalyzer(EquityCurve, _name="equity")

    # 7. Print header & run
    if not quiet:
        print_header(config, strategy_name)

    results = cerebro.run()
    strat = results[0]

    if not quiet:
        # 8. Print console results
        print_results(strat, config)

        # 9. Generate HTML dashboard
        generate_dashboard(strat, config)

    return strat
