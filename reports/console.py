"""Console (ANSI) output for backtest results."""


# ── ANSI Colors ──────────────────────────────────────────────────────
class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    GREEN   = "\033[32m"
    RED     = "\033[31m"
    YELLOW  = "\033[33m"
    CYAN    = "\033[36m"
    WHITE   = "\033[97m"
    BGREEN  = "\033[1;32m"
    BRED    = "\033[1;31m"
    BCYAN   = "\033[1;36m"
    BYELLOW = "\033[1;33m"
    BWHITE  = "\033[1;97m"
    BG_G    = "\033[42m"
    BG_R    = "\033[41m"


def _pnl(value, prefix="$", suffix=""):
    if value > 0:
        return f"{C.BGREEN}+{prefix}{value:,.2f}{suffix}{C.RESET}"
    elif value < 0:
        return f"{C.BRED}{prefix}{value:,.2f}{suffix}{C.RESET}"
    return f"{C.DIM}{prefix}{value:,.2f}{suffix}{C.RESET}"


def _pct(value):
    if value > 0:
        return f"{C.BGREEN}+{value:.2f}%{C.RESET}"
    elif value < 0:
        return f"{C.BRED}{value:.2f}%{C.RESET}"
    return f"{C.DIM}{value:.2f}%{C.RESET}"


def _bar(width=60):
    return f"{C.DIM}{'─' * width}{C.RESET}"


def print_header(config: dict, strategy_name: str = ""):
    """Print the backtest header banner."""
    symbol = config["symbol"]
    timeframe = config["timeframe"]
    start = config["start_date"]
    end = config["end_date"]
    initial_cash = config["initial_cash"]
    commission = config["commission"]
    params = config.get("strategy_params", {})

    # Build a generic params display: key=value pairs
    params_str = ", ".join(f"{k}={v}" for k, v in params.items()) if params else "defaults"

    print()
    print(f"  {C.BCYAN}{'▄' * 56}{C.RESET}")
    print(f"  {C.BCYAN}█{C.RESET}  {C.BWHITE}BACKTEST{C.RESET}  "
          f"{C.BCYAN}{strategy_name}{C.RESET}"
          f"{' ' * max(1, 43 - len(strategy_name))}{C.BCYAN}█{C.RESET}")
    print(f"  {C.BCYAN}{'▀' * 56}{C.RESET}")
    print()
    print(f"  {C.BOLD}Symbol{C.RESET}     {C.BCYAN}{symbol}{C.RESET}")
    print(f"  {C.BOLD}Timeframe{C.RESET}  {C.BCYAN}{timeframe}{C.RESET}")
    print(f"  {C.BOLD}Period{C.RESET}     {start}  →  {end}")
    print(f"  {C.BOLD}Strategy{C.RESET}   {C.BYELLOW}{params_str}{C.RESET}")
    print(f"  {C.BOLD}Capital{C.RESET}    {C.BWHITE}${initial_cash:,.2f}{C.RESET}")
    print(f"  {C.BOLD}Commission{C.RESET} {commission * 100:.1f}%")
    print(f"  {C.BOLD}Sizing{C.RESET}     All-in (100% capital per trade)")
    print()
    print(f"  {_bar(56)}")
    print(f"  {C.DIM}  Running backtest...{C.RESET}")
    print()


def print_results(strat, config: dict):
    """Print the full backtest results to the terminal."""
    initial_cash = config["initial_cash"]

    # ── Parse results ────────────────────────────────────────────────
    final_value = strat.broker.getvalue()
    total_return_pct = ((final_value / initial_cash) - 1) * 100
    total_pnl = final_value - initial_cash

    sharpe = strat.analyzers.sharpe.get_analysis()
    sharpe_val = sharpe.get("sharperatio")

    dd = strat.analyzers.drawdown.get_analysis()
    max_dd = dd.max.drawdown

    ta = strat.analyzers.trades.get_analysis()
    total_trades = ta.get("total", {}).get("total", 0)
    won = ta.get("won", {}).get("total", 0)
    lost = ta.get("lost", {}).get("total", 0)
    win_rate = (won / total_trades * 100) if total_trades > 0 else 0

    trade_list = strat.analyzers.tradelist.get_analysis()
    wins = [t["pnl_net"] for t in trade_list if t["pnl_net"] >= 0]
    losses = [t["pnl_net"] for t in trade_list if t["pnl_net"] < 0]
    avg_win = sum(wins) / len(wins) if wins else 0
    avg_loss = sum(losses) / len(losses) if losses else 0
    largest_win = max(wins) if wins else 0
    largest_loss = min(losses) if losses else 0
    profit_factor = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else float("inf")

    # ── Results banner ───────────────────────────────────────────────
    if total_pnl >= 0:
        banner_bg = C.BG_G
        result_word = "PROFITABLE"
    else:
        banner_bg = C.BG_R
        result_word = "UNPROFITABLE"

    print()
    print(f"  {_bar(56)}")
    print()
    print(f"  {banner_bg}{C.BWHITE}  {result_word}  {C.RESET}  Net P&L: {_pnl(total_pnl)}")
    print()

    # ── Portfolio summary ────────────────────────────────────────────
    print(f"  {C.BWHITE}PORTFOLIO{C.RESET}")
    print(f"  {_bar(56)}")
    print(f"  Starting Capital    {C.WHITE}${initial_cash:>12,.2f}{C.RESET}")
    print(f"  Final Value         {C.BWHITE}${final_value:>12,.2f}{C.RESET}")
    print(f"  Net P&L             {_pnl(total_pnl):>30s}")
    print(f"  Total Return        {_pct(total_return_pct):>30s}")
    print()

    # ── Risk metrics ─────────────────────────────────────────────────
    print(f"  {C.BWHITE}RISK METRICS{C.RESET}")
    print(f"  {_bar(56)}")
    if sharpe_val is not None:
        sharpe_color = C.BGREEN if sharpe_val > 0 else C.BRED
        print(f"  Sharpe Ratio        {sharpe_color}{sharpe_val:>12.2f}{C.RESET}")
    else:
        print(f"  Sharpe Ratio        {C.DIM}{'N/A':>12}{C.RESET}")
    print(f"  Max Drawdown        {C.BRED}{max_dd:>11.2f}%{C.RESET}")
    pf_str = f"{profit_factor:.2f}" if profit_factor < 100 else "∞"
    pf_color = C.BGREEN if profit_factor > 1 else C.BRED
    print(f"  Profit Factor       {pf_color}{pf_str:>12}{C.RESET}")
    print()

    # ── Trade summary ────────────────────────────────────────────────
    print(f"  {C.BWHITE}TRADES{C.RESET}")
    print(f"  {_bar(56)}")
    print(f"  Total Trades        {C.WHITE}{total_trades:>12}{C.RESET}")

    if total_trades > 0:
        won_bar_len = int(won / total_trades * 30) if total_trades > 0 else 0
        lost_bar_len = 30 - won_bar_len
        bar_visual = (
            f"{C.BGREEN}{'█' * won_bar_len}{C.RESET}"
            f"{C.BRED}{'█' * lost_bar_len}{C.RESET}"
        )
        print(f"  Won / Lost          {C.BGREEN}{won}{C.RESET} / {C.BRED}{lost}{C.RESET}")
        print(f"  Win Rate            {bar_visual} {_pct(win_rate)}")
        print(f"  Avg Win             {_pnl(avg_win)}")
        print(f"  Avg Loss            {_pnl(avg_loss)}")
        print(f"  Largest Win         {_pnl(largest_win)}")
        print(f"  Largest Loss        {_pnl(largest_loss)}")
    else:
        print(f"  {C.DIM}No trades executed{C.RESET}")

    print()
    print(f"  {_bar(56)}")

    # ── Trade log table ──────────────────────────────────────────────
    if trade_list:
        print()
        print(f"  {C.BWHITE}TRADE LOG{C.RESET}")
        print(f"  {_bar(56)}")
        print(f"  {C.DIM}{'#':>3}  {'Entry':>10}  {'Exit':>10}  {'Shares':>6}  "
              f"{'Entry $':>9}  {'Exit $':>9}  {'Net P&L':>10}{C.RESET}")
        print(f"  {C.DIM}{'─'*3}  {'─'*10}  {'─'*10}  {'─'*6}  "
              f"{'─'*9}  {'─'*9}  {'─'*10}{C.RESET}")
        for i, t in enumerate(trade_list, 1):
            pnl_color = C.BGREEN if t["pnl_net"] >= 0 else C.BRED
            print(
                f"  {C.DIM}{i:>3}{C.RESET}  "
                f"{t['entry_date'].strftime('%Y-%m-%d'):>10}  "
                f"{t['exit_date'].strftime('%Y-%m-%d'):>10}  "
                f"{t['size']:>6}  "
                f"${t['entry_price']:>8,.2f}  "
                f"${t['exit_price']:>8,.2f}  "
                f"{pnl_color}${t['pnl_net']:>+9,.2f}{C.RESET}"
            )
        print(f"  {C.DIM}{'─'*3}  {'─'*10}  {'─'*10}  {'─'*6}  "
              f"{'─'*9}  {'─'*9}  {'─'*10}{C.RESET}")
        total_comm = sum(t["commission"] for t in trade_list)
        print(f"  {C.DIM}Total commissions paid: ${total_comm:,.2f}{C.RESET}")

    print()
    print(f"  {_bar(56)}")
    print(f"  {C.DIM}  Opening performance dashboard...{C.RESET}")
    print()
