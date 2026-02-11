"""Web-based performance dashboard.

Generates a self-contained HTML file with Plotly charts and opens it
in the default browser. Tabs: Overview, Trades, Analysis.
"""

import json
import os
import webbrowser
from collections import defaultdict
from datetime import date, datetime

import numpy as np


def compute_results(strat, config: dict) -> dict:
    """Compute all dashboard metrics. Returns a JSON-serializable dict."""

    initial_cash = config["initial_cash"]
    symbol = config["symbol"]
    timeframe = config["timeframe"]
    strategy_params = config.get("strategy_params", {})

    # Build a generic params display string
    params_str = ", ".join(f"{k}={v}" for k, v in strategy_params.items()) if strategy_params else "defaults"

    # ── Gather data ──────────────────────────────────────────────────
    equity_data = strat.analyzers.equity.get_analysis()
    dates = equity_data["dates"]
    equity = np.array(equity_data["equity"])
    closes = equity_data["closes"]

    trade_list = strat.analyzers.tradelist.get_analysis()

    sharpe_data = strat.analyzers.sharpe.get_analysis()
    sharpe_val = sharpe_data.get("sharperatio")

    dd_data = strat.analyzers.drawdown.get_analysis()
    max_dd = dd_data.max.drawdown

    ta = strat.analyzers.trades.get_analysis()
    total_trades = ta.get("total", {}).get("total", 0)
    won = ta.get("won", {}).get("total", 0)
    lost = ta.get("lost", {}).get("total", 0)

    final_value = equity[-1] if len(equity) else initial_cash
    total_return = ((final_value / initial_cash) - 1) * 100
    total_pnl = final_value - initial_cash

    # Trade stats
    pnls = [t["pnl_net"] for t in trade_list]
    wins_list = [p for p in pnls if p >= 0]
    losses_list = [p for p in pnls if p < 0]
    avg_win = np.mean(wins_list) if wins_list else 0
    avg_loss = np.mean(losses_list) if losses_list else 0
    largest_win = max(pnls) if pnls else 0
    largest_loss = min(pnls) if pnls else 0
    # True gross values (before commission)
    gross_pnls = [t["pnl_gross"] for t in trade_list]
    total_gross_profit = sum(p for p in gross_pnls if p >= 0)
    total_gross_loss = sum(p for p in gross_pnls if p < 0)
    profit_factor = abs(total_gross_profit / total_gross_loss) if total_gross_loss != 0 else float("inf")
    win_rate = (won / total_trades * 100) if total_trades else 0
    if total_trades:
        expectancy = (won / total_trades * avg_win) + (lost / total_trades * avg_loss)
    else:
        expectancy = 0
    total_comm = sum(t["commission"] for t in trade_list)

    # Drawdown series
    peak = np.maximum.accumulate(equity)
    drawdown_pct = np.where(peak > 0, (peak - equity) / peak * 100, 0)

    # Cumulative P&L
    cum_pnl = list(np.cumsum(pnls)) if pnls else []

    # Monthly returns
    monthly = defaultdict(list)
    for d, e in zip(dates, equity):
        monthly[d.strftime("%Y-%m")].append(e)
    sorted_months = sorted(monthly.keys())
    month_labels = []
    month_returns = []
    prev_val = initial_cash
    for m in sorted_months:
        end_val = monthly[m][-1]
        ret = ((end_val / prev_val) - 1) * 100 if prev_val else 0
        month_labels.append(m)
        month_returns.append(round(ret, 2))
        prev_val = end_val

    # ── Per-trade derived data ───────────────────────────────────────
    trade_return_pcts = []
    holding_days = []
    for t in trade_list:
        cost_basis = t["entry_price"] * t["size"]
        ret_pct = (t["pnl_net"] / cost_basis * 100) if cost_basis != 0 else 0
        trade_return_pcts.append(round(ret_pct, 2))
        days = (t["exit_date"] - t["entry_date"]).days
        holding_days.append(days)

    payoff_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else None
    avg_holding = sum(holding_days) / len(holding_days) if holding_days else 0

    # ── Win/loss streaks ─────────────────────────────────────────────
    streaks = []
    if pnls:
        current_streak = 1 if pnls[0] >= 0 else -1
        for i in range(1, len(pnls)):
            if pnls[i] >= 0 and current_streak > 0:
                current_streak += 1
            elif pnls[i] < 0 and current_streak < 0:
                current_streak -= 1
            else:
                streaks.append(current_streak)
                current_streak = 1 if pnls[i] >= 0 else -1
        streaks.append(current_streak)

    # ── Sortino ratio ────────────────────────────────────────────────
    sortino_val = None
    if len(equity) > 1:
        daily_returns = np.diff(equity) / equity[:-1]
        downside_returns = daily_returns[daily_returns < 0]
        downside_std = np.std(downside_returns) if len(downside_returns) > 0 else 0
        if downside_std > 0:
            sortino_val = round(float(np.mean(daily_returns) / downside_std * np.sqrt(252)), 2)

    # ── Calmar ratio ─────────────────────────────────────────────────
    calmar_val = None
    if len(dates) > 1 and max_dd > 0:
        n_bars = len(dates)
        annual_return_pct = total_return / (n_bars / 252)
        calmar_val = round(abs(annual_return_pct / max_dd), 2)

    # ── Max drawdown duration ────────────────────────────────────────
    max_dd_duration = 0
    current_dd_duration = 0
    for dd in drawdown_pct:
        if dd > 0:
            current_dd_duration += 1
            max_dd_duration = max(max_dd_duration, current_dd_duration)
        else:
            current_dd_duration = 0

    # ── Recovery factor ──────────────────────────────────────────────
    max_dd_dollars = float(np.max(peak - equity)) if len(equity) > 0 else 0
    recovery_factor = round(abs(total_pnl / max_dd_dollars), 2) if max_dd_dollars > 0 else None

    # ── Monthly returns heatmap data ─────────────────────────────────
    heatmap_data = defaultdict(lambda: {})
    for label, ret in zip(month_labels, month_returns):
        year, month = label.split("-")
        heatmap_data[year][int(month)] = ret
    # Build structured heatmap: list of {year, months: [12 values]}
    heatmap_years = sorted(heatmap_data.keys())
    heatmap_rows = []
    for yr in heatmap_years:
        months = [heatmap_data[yr].get(m, None) for m in range(1, 13)]
        annual = sum(v for v in months if v is not None)
        heatmap_rows.append({"year": yr, "months": months, "annual": round(annual, 2)})

    # ── Rolling win rate (trailing 5 trades) ─────────────────────────
    rolling_window = 5
    rolling_win_rates = []
    for i in range(len(pnls)):
        start = max(0, i - rolling_window + 1)
        window = pnls[start:i + 1]
        wr = sum(1 for p in window if p >= 0) / len(window) * 100
        rolling_win_rates.append(round(wr, 1))

    # ── Return distribution stats ────────────────────────────────────
    mean_return_pct = round(float(np.mean(trade_return_pcts)), 2) if trade_return_pcts else 0
    skew_val = None
    kurtosis_val = None
    if len(trade_return_pcts) >= 3:
        arr = np.array(trade_return_pcts)
        n = len(arr)
        m = np.mean(arr)
        s = np.std(arr, ddof=1)
        if s > 0:
            skew_val = round(float((n / ((n - 1) * (n - 2))) * np.sum(((arr - m) / s) ** 3)), 2)
            if n >= 4:
                kurtosis_val = round(float(
                    (n * (n + 1)) / ((n - 1) * (n - 2) * (n - 3)) *
                    np.sum(((arr - m) / s) ** 4) -
                    3 * (n - 1) ** 2 / ((n - 2) * (n - 3))
                ), 2)

    # ── Build result dict ────────────────────────────────────────────
    def _dt(d):
        if isinstance(d, datetime):
            # Backtrader uses 23:59:59 for daily/weekly bars — strip to date-only
            if d.hour == 23 and d.minute == 59:
                return d.strftime("%Y-%m-%d")
            # Real intraday time — preserve it
            return d.strftime("%Y-%m-%d %H:%M")
        return d.strftime("%Y-%m-%d") if isinstance(d, date) else str(d)

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "params_str": params_str,
        "initial_cash": initial_cash,
        "final_value": round(final_value, 2),
        "total_pnl": round(total_pnl, 2),
        "total_return": round(total_return, 2),
        "total_trades": total_trades,
        "won": won,
        "lost": lost,
        "win_rate": round(win_rate, 1),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "largest_win": round(largest_win, 2),
        "largest_loss": round(largest_loss, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor < 1e6 else None,
        "expectancy": round(expectancy, 2),
        "sharpe": round(sharpe_val, 2) if sharpe_val is not None else None,
        "max_drawdown": round(max_dd, 2),
        "total_commission": round(total_comm, 2),
        "total_gross_profit": round(total_gross_profit, 2),
        "total_gross_loss": round(total_gross_loss, 2),
        # Series
        "dates": [_dt(d) for d in dates],
        "equity": [round(e, 2) for e in equity],
        "peak": [round(p, 2) for p in peak],
        "drawdown_pct": [round(d, 2) for d in drawdown_pct],
        "pnl_series": [round(e - initial_cash, 2) for e in equity],
        "closes": [round(c, 2) for c in closes],
        # Trades
        "trades": [
            {
                "num": i + 1,
                "entry_date": _dt(t["entry_date"]),
                "exit_date": _dt(t["exit_date"]),
                "size": t["size"],
                "entry_price": round(t["entry_price"], 2),
                "exit_price": round(t["exit_price"], 2),
                "pnl_gross": round(t["pnl_gross"], 2),
                "pnl_net": round(t["pnl_net"], 2),
                "commission": round(t["commission"], 2),
                "return_pct": trade_return_pcts[i],
                "holding_days": holding_days[i],
            }
            for i, t in enumerate(trade_list)
        ],
        "trade_pnls": [round(p, 2) for p in pnls],
        "trade_return_pcts": trade_return_pcts,
        "holding_days": holding_days,
        "cum_pnl": [round(c, 2) for c in cum_pnl],
        "month_labels": month_labels,
        "month_returns": month_returns,
        # Trades tab data
        "payoff_ratio": round(payoff_ratio, 2) if payoff_ratio is not None else None,
        "avg_holding": round(avg_holding, 1),
        "streaks": streaks,
        # Analysis tab data
        "sortino": sortino_val,
        "calmar": calmar_val,
        "max_dd_duration": max_dd_duration,
        "recovery_factor": recovery_factor,
        "heatmap_rows": heatmap_rows,
        "rolling_win_rates": rolling_win_rates,
        "mean_return_pct": mean_return_pct,
        "skew": skew_val,
        "kurtosis": kurtosis_val,
    }


def generate(strat, config: dict):
    """Build HTML dashboard and open in browser."""
    data = compute_results(strat, config)
    js_data = json.dumps(data)

    html = _build_html(js_data)

    out_path = os.path.join("reports", "dashboard.html")
    os.makedirs("reports", exist_ok=True)
    with open(out_path, "w") as f:
        f.write(html)

    abs_path = os.path.abspath(out_path)
    print(f"  Dashboard saved to: {abs_path}")
    webbrowser.open(f"file://{abs_path}")


def _build_html(js_data: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Backtest Dashboard</title>
<script src="https://cdn.plot.ly/plotly-2.35.0.min.js"></script>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #0b0b1a; color: #e0e0e0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; }}

/* ── Header ─────────────────────────────────────────── */
.header {{ background: linear-gradient(135deg, #0f0f2a 0%, #1a1a3e 100%); padding: 24px 32px; border-bottom: 1px solid #2a2a4e; }}
.header h1 {{ font-size: 22px; font-weight: 700; }}
.header h1 .sym {{ color: #00e5ff; }}
.header h1 .dim {{ color: #606080; font-weight: 400; }}
.header-sub {{ color: #808090; font-size: 13px; margin-top: 4px; }}

/* ── Tabs ───────────────────────────────────────────── */
.tabs {{ display: flex; gap: 0; background: #0f0f25; border-bottom: 2px solid #1a1a3e; padding: 0 32px; }}
.tab {{ padding: 12px 24px; font-size: 14px; font-weight: 600; color: #606080; cursor: pointer;
        border-bottom: 2px solid transparent; margin-bottom: -2px; transition: all 0.2s; user-select: none; }}
.tab:hover {{ color: #a0a0b0; }}
.tab.active {{ color: #00e5ff; border-bottom-color: #00e5ff; }}
.tab-content {{ display: none; padding: 24px 32px; }}
.tab-content.active {{ display: block; }}

/* ── Cards ──────────────────────────────────────────── */
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }}
.card {{ background: #12122a; border: 1px solid #1e1e3e; border-radius: 12px; padding: 18px 20px; }}
.card .label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #606080; margin-bottom: 6px; }}
.card .value {{ font-size: 24px; font-weight: 700; }}
.card .sub {{ font-size: 12px; color: #606080; margin-top: 4px; }}
.green {{ color: #00e676; }}
.red {{ color: #ff1744; }}
.cyan {{ color: #00e5ff; }}
.yellow {{ color: #ffea00; }}
.dim {{ color: #606080; }}

/* ── Chart containers ───────────────────────────────── */
.chart-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }}
.chart-row.wide {{ grid-template-columns: 1fr; }}
.chart-row.tri {{ grid-template-columns: 2fr 1fr; }}
.chart-box {{ background: #12122a; border: 1px solid #1e1e3e; border-radius: 12px; padding: 16px; overflow: hidden; }}
.chart-box h3 {{ font-size: 13px; text-transform: uppercase; letter-spacing: 1px; color: #808090; margin-bottom: 12px; }}

/* ── Trade table ────────────────────────────────────── */
.trade-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
.trade-table th {{ text-align: left; padding: 10px 12px; color: #606080; font-size: 11px; text-transform: uppercase;
                   letter-spacing: 1px; border-bottom: 1px solid #1e1e3e; }}
.trade-table td {{ padding: 10px 12px; border-bottom: 1px solid #0e0e24; }}
.trade-table tr:hover td {{ background: #16163a; }}
.trade-table .num {{ color: #606080; }}
.trade-table .pnl-pos {{ color: #00e676; font-weight: 600; }}
.trade-table .pnl-neg {{ color: #ff1744; font-weight: 600; }}

/* ── Stats grid ─────────────────────────────────────── */
.stats-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0; }}
.stat-row {{ display: flex; justify-content: space-between; padding: 10px 16px; border-bottom: 1px solid #0e0e24; }}
.stat-row .sl {{ color: #606080; font-size: 13px; }}
.stat-row .sv {{ font-size: 13px; font-weight: 600; }}

/* ── Heatmap ────────────────────────────────────────── */
.heatmap {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
.heatmap th {{ padding: 8px 6px; color: #606080; font-size: 11px; text-transform: uppercase;
               letter-spacing: 0.5px; text-align: center; border-bottom: 1px solid #1e1e3e; }}
.heatmap td {{ padding: 8px 6px; text-align: center; font-weight: 600; font-size: 12px; border: 1px solid #0e0e24; }}
.heatmap .year-label {{ color: #808090; font-weight: 700; text-align: left; padding-left: 12px; }}

/* ── Responsive ─────────────────────────────────────── */
@media (max-width: 900px) {{
  .chart-row, .chart-row.tri {{ grid-template-columns: 1fr; }}
  .stats-grid {{ grid-template-columns: 1fr; }}
  .cards {{ grid-template-columns: repeat(2, 1fr); }}
}}
</style>
</head>
<body>

<div class="header">
  <h1><span class="sym" id="h-sym"></span> <span class="dim">·</span> <span id="h-strat"></span> <span class="dim">·</span> <span id="h-tf"></span></h1>
  <div class="header-sub" id="h-sub"></div>
</div>

<div class="tabs">
  <div class="tab active" onclick="switchTab('overview',this)">Overview</div>
  <div class="tab" onclick="switchTab('trades',this)">Trades</div>
  <div class="tab" onclick="switchTab('analysis',this)">Analysis</div>
</div>

<!-- ══════════════════ OVERVIEW TAB ══════════════════ -->
<div id="tab-overview" class="tab-content active">
  <div class="cards" id="overview-cards"></div>
  <div class="chart-row wide">
    <div class="chart-box"><h3>Equity Curve</h3><div id="chart-equity" style="height:340px"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h3>Profit / Loss</h3><div id="chart-dd" style="height:240px"></div></div>
    <div class="chart-box"><h3>Monthly Returns</h3><div id="chart-monthly" style="height:240px"></div></div>
  </div>
</div>

<!-- ══════════════════ TRADES TAB ══════════════════ -->
<div id="tab-trades" class="tab-content">
  <div class="cards" id="trades-cards"></div>
  <div class="chart-row wide">
    <div class="chart-box"><h3>Price Chart with Trade Signals</h3><div id="chart-price-trades" style="height:400px"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h3>Trade Returns (%)</h3><div id="chart-trade-returns" style="height:300px"></div></div>
    <div class="chart-box"><h3>Holding Period vs Return</h3><div id="chart-scatter" style="height:300px"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h3>Win / Loss Streaks</h3><div id="chart-streaks" style="height:300px"></div></div>
    <div class="chart-box"><h3>Win / Loss</h3><div id="chart-pie" style="height:300px"></div></div>
  </div>
  <div class="chart-box" style="margin-top:16px">
    <h3>Trade Log</h3>
    <div style="overflow-x:auto"><table class="trade-table" id="trade-table"></table></div>
  </div>
</div>

<!-- ══════════════════ ANALYSIS TAB ══════════════════ -->
<div id="tab-analysis" class="tab-content">
  <div class="cards" id="analysis-cards"></div>
  <div class="chart-row wide">
    <div class="chart-box"><h3>Underwater (Drawdown) Chart</h3><div id="chart-underwater" style="height:300px"></div></div>
  </div>
  <div class="chart-row wide">
    <div class="chart-box"><h3>Monthly Returns Heatmap</h3><div id="heatmap-container" style="overflow-x:auto"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h3>Return Distribution (%)</h3><div id="chart-dist" style="height:300px"></div></div>
    <div class="chart-box"><h3>Rolling Win Rate (trailing 5 trades)</h3><div id="chart-rolling-wr" style="height:300px"></div></div>
  </div>
</div>

<script>
const D = {js_data};

// ── Helpers ────────────────────────────────────────────
const fmt = (v, d=2) => v.toLocaleString(undefined, {{minimumFractionDigits:d, maximumFractionDigits:d}});
const pnlClass = v => v >= 0 ? 'green' : 'red';
const pnlSign = v => v >= 0 ? '+' : '';
const PLOTLY_LAYOUT = {{
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: '#0e0e24',
  font: {{ color: '#808090', size: 11 }},
  margin: {{ l: 50, r: 20, t: 10, b: 40 }},
  xaxis: {{ gridcolor: '#1a1a3e', zerolinecolor: '#1a1a3e' }},
  yaxis: {{ gridcolor: '#1a1a3e', zerolinecolor: '#1a1a3e' }},
}};
const PLOTLY_CFG = {{ displayModeBar: false, responsive: true }};

const _tabInits = {{}};
const _tabReady = {{}};
function switchTab(name, el) {{
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  const tab = document.getElementById('tab-' + name);
  tab.classList.add('active');
  el.classList.add('active');
  // Wait for browser reflow before rendering Plotly (needs non-zero dimensions)
  requestAnimationFrame(function() {{
    if (_tabInits[name] && !_tabReady[name]) {{
      _tabReady[name] = true;
      _tabInits[name]();
    }}
    tab.querySelectorAll('.js-plotly-plot').forEach(p => Plotly.Plots.resize(p));
  }});
}}

// ── Header ────────────────────────────────────────────
document.getElementById('h-sym').textContent = D.symbol;
document.getElementById('h-strat').textContent = D.params_str;
document.getElementById('h-tf').textContent = D.timeframe;
document.getElementById('h-sub').textContent = `$${{fmt(D.initial_cash)}} initial  ·  All-in sizing  ·  ${{D.dates[0]}} to ${{D.dates[D.dates.length-1]}}  ·  ${{D.dates.length}} bars`;

// ── Overview Cards ────────────────────────────────────
(function() {{
  const c = document.getElementById('overview-cards');
  const cards = [
    ['Net P&L', `${{pnlSign(D.total_pnl)}}$${{fmt(D.total_pnl)}}`, pnlClass(D.total_pnl), `${{pnlSign(D.total_return)}}${{fmt(D.total_return)}}%`],
    ['Final Value', `$${{fmt(D.final_value)}}`, 'cyan', `from $${{fmt(D.initial_cash)}}`],
    ['Win Rate', `${{D.win_rate}}%`, D.win_rate > 50 ? 'green' : 'yellow', `${{D.won}}W / ${{D.lost}}L of ${{D.total_trades}}`],
    ['Sharpe Ratio', D.sharpe !== null ? fmt(D.sharpe) : 'N/A', D.sharpe > 0 ? 'green' : 'red', 'risk-adjusted return'],
    ['Max Drawdown', `${{fmt(D.max_drawdown)}}%`, 'red', 'peak to trough'],
    ['Profit Factor', D.profit_factor !== null ? fmt(D.profit_factor) : '∞', D.profit_factor > 1 ? 'green' : 'red', 'gross profit / loss'],
  ];
  c.innerHTML = cards.map(([l,v,cl,s]) =>
    `<div class="card"><div class="label">${{l}}</div><div class="value ${{cl}}">${{v}}</div><div class="sub">${{s}}</div></div>`
  ).join('');
}})();

// ── Equity Chart ──────────────────────────────────────
Plotly.newPlot('chart-equity', [
  {{ x: D.dates, y: D.equity, type: 'scatter', mode: 'lines', name: 'Portfolio',
     line: {{ color: '#00e5ff', width: 2 }}, fill: 'tozeroy', fillcolor: 'rgba(0,229,255,0.05)' }},
  {{ x: D.dates, y: D.peak, type: 'scatter', mode: 'lines', name: 'Peak',
     line: {{ color: '#ffffff20', width: 1, dash: 'dot' }} }},
], {{
  ...PLOTLY_LAYOUT,
  yaxis: {{ ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: ',.0f' }},
  showlegend: false,
  shapes: [{{ type: 'line', y0: D.initial_cash, y1: D.initial_cash, x0: D.dates[0], x1: D.dates[D.dates.length-1],
              line: {{ color: '#ffea0040', dash: 'dash', width: 1 }} }}],
}}, PLOTLY_CFG);

// ── Profit / Loss Chart ───────────────────────────────
Plotly.newPlot('chart-dd', [
  {{ x: D.dates, y: D.pnl_series.map(v => Math.max(0, v)), type: 'scatter', mode: 'lines',
     name: 'Profit', line: {{ color: '#00e676', width: 0 }}, fill: 'tozeroy', fillcolor: 'rgba(0,230,118,0.25)' }},
  {{ x: D.dates, y: D.pnl_series.map(v => Math.min(0, v)), type: 'scatter', mode: 'lines',
     name: 'Loss', line: {{ color: '#ff1744', width: 0 }}, fill: 'tozeroy', fillcolor: 'rgba(255,23,68,0.25)' }},
  {{ x: D.dates, y: D.pnl_series, type: 'scatter', mode: 'lines',
     name: 'P&L', line: {{ color: '#00e5ff', width: 1.5 }}, showlegend: false }},
], {{
  ...PLOTLY_LAYOUT,
  yaxis: {{ ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: '+,.0f' }},
  showlegend: false,
  shapes: [{{ type: 'line', y0: 0, y1: 0, x0: D.dates[0], x1: D.dates[D.dates.length-1],
              line: {{ color: '#ffffff20', width: 1 }} }}],
}}, PLOTLY_CFG);

// ── Monthly Returns ───────────────────────────────────
Plotly.newPlot('chart-monthly', [
  {{ x: D.month_labels, y: D.month_returns, type: 'bar', name: 'Return',
     marker: {{ color: D.month_returns.map(v => v >= 0 ? '#00e676' : '#ff1744') }} }},
], {{
  ...PLOTLY_LAYOUT,
  yaxis: {{ ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%' }},
  showlegend: false,
}}, PLOTLY_CFG);

// ══════════════════════════════════════════════════════
// ── TRADES TAB ────────────────────────────────────────
// ══════════════════════════════════════════════════════

// ── Trades Cards (6 cards — rendered immediately, no Plotly) ──
(function() {{
  const c = document.getElementById('trades-cards');
  const cards = [
    ['Total Trades', D.total_trades, 'cyan', `${{D.won}}W / ${{D.lost}}L`],
    ['Win Rate', `${{D.win_rate}}%`, D.win_rate > 50 ? 'green' : 'yellow', `${{D.won}} of ${{D.total_trades}} trades`],
    ['Payoff Ratio', D.payoff_ratio !== null ? fmt(D.payoff_ratio) : 'N/A', D.payoff_ratio > 1 ? 'green' : 'red', 'avg win / avg loss'],
    ['Expectancy', `${{pnlSign(D.expectancy)}}$${{fmt(D.expectancy)}}`, pnlClass(D.expectancy), 'per trade'],
    ['Avg Holding', `${{D.avg_holding}} days`, 'cyan', 'trade duration'],
    ['Best / Worst', `${{pnlSign(D.largest_win)}}$${{fmt(D.largest_win)}}`, 'green', `worst: $${{fmt(D.largest_loss)}}`],
  ];
  c.innerHTML = cards.map(([l,v,cl,s]) =>
    `<div class="card"><div class="label">${{l}}</div><div class="value ${{cl}}">${{v}}</div><div class="sub">${{s}}</div></div>`
  ).join('');
}})();

// ── Deferred Plotly charts for Trades tab ─────────────
_tabInits.trades = function() {{

// ── Price Chart with Trade Signals ────────────────────
(function() {{
  const traces = [
    {{ x: D.dates, y: D.closes, type: 'scatter', mode: 'lines', name: D.symbol,
       line: {{ color: '#00e5ff', width: 1.5 }} }},
  ];
  if (D.trades.length > 0) {{
    // Buy signals
    traces.push({{
      x: D.trades.map(t => t.entry_date),
      y: D.trades.map(t => t.entry_price),
      mode: 'markers', type: 'scatter', name: 'Buy',
      marker: {{ symbol: 'triangle-up', size: 12, color: '#00e676',
                 line: {{ width: 1, color: '#00e676' }} }},
      text: D.trades.map(t => `#${{t.num}} Buy @ $${{fmt(t.entry_price)}}`),
      hoverinfo: 'text',
    }});
    // Sell signals
    traces.push({{
      x: D.trades.map(t => t.exit_date),
      y: D.trades.map(t => t.exit_price),
      mode: 'markers', type: 'scatter', name: 'Sell',
      marker: {{ symbol: 'triangle-down', size: 12, color: '#ff1744',
                 line: {{ width: 1, color: '#ff1744' }} }},
      text: D.trades.map(t => `#${{t.num}} Sell @ $${{fmt(t.exit_price)}} (${{pnlSign(t.pnl_net)}}$${{fmt(t.pnl_net)}})`),
      hoverinfo: 'text',
    }});
    // Trade spans — colored segments connecting buy to sell
    D.trades.forEach(t => {{
      traces.push({{
        x: [t.entry_date, t.exit_date],
        y: [t.entry_price, t.exit_price],
        mode: 'lines', type: 'scatter',
        line: {{ color: t.pnl_net >= 0 ? 'rgba(0,230,118,0.3)' : 'rgba(255,23,68,0.3)', width: 8 }},
        showlegend: false, hoverinfo: 'skip',
      }});
    }});
  }}
  Plotly.newPlot('chart-price-trades', traces, {{
    ...PLOTLY_LAYOUT,
    yaxis: {{ ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: ',.2f',
              title: {{ text: D.symbol, font: {{ size: 12, color: '#606080' }} }} }},
    showlegend: true,
    legend: {{ font: {{ color: '#808090' }}, orientation: 'h', y: 1.08 }},
  }}, PLOTLY_CFG);
}})();

// ── Holding Period vs Return Scatter ──────────────────
(function() {{
  if (D.trades.length === 0) return;
  const wins = D.trades.filter(t => t.pnl_net >= 0);
  const losses = D.trades.filter(t => t.pnl_net < 0);
  const maxAbsRet = Math.max(...D.trade_return_pcts.map(Math.abs), 1);
  const sizeScale = (r) => Math.max(6, Math.min(30, Math.abs(r) / maxAbsRet * 25 + 5));

  const traces = [];
  if (wins.length > 0) {{
    traces.push({{
      x: wins.map(t => t.holding_days),
      y: wins.map(t => t.return_pct),
      mode: 'markers', type: 'scatter', name: 'Wins',
      marker: {{ color: '#00e676', opacity: 0.7, size: wins.map(t => sizeScale(t.return_pct)),
                 line: {{ color: '#00e67640', width: 1 }} }},
      text: wins.map(t => `#${{t.num}}: ${{t.return_pct.toFixed(2)}}% (${{t.holding_days}}d)`),
      hoverinfo: 'text',
    }});
  }}
  if (losses.length > 0) {{
    traces.push({{
      x: losses.map(t => t.holding_days),
      y: losses.map(t => t.return_pct),
      mode: 'markers', type: 'scatter', name: 'Losses',
      marker: {{ color: '#ff1744', opacity: 0.7, size: losses.map(t => sizeScale(t.return_pct)),
                 line: {{ color: '#ff174440', width: 1 }} }},
      text: losses.map(t => `#${{t.num}}: ${{t.return_pct.toFixed(2)}}% (${{t.holding_days}}d)`),
      hoverinfo: 'text',
    }});
  }}

  Plotly.newPlot('chart-scatter', traces, {{
    ...PLOTLY_LAYOUT,
    xaxis: {{ ...PLOTLY_LAYOUT.xaxis, title: {{ text: 'Days Held', font: {{ size: 11, color: '#606080' }} }} }},
    yaxis: {{ ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: {{ text: 'Return %', font: {{ size: 11, color: '#606080' }} }} }},
    showlegend: true,
    legend: {{ font: {{ color: '#808090' }}, x: 1, xanchor: 'right', y: 1 }},
    shapes: [{{ type: 'line', y0: 0, y1: 0, x0: 0, x1: Math.max(...D.holding_days, 1),
                line: {{ color: '#ffffff20', width: 1, dash: 'dash' }} }}],
  }}, PLOTLY_CFG);
}})();

// ── Trade Returns (%) Bar Chart ───────────────────────
(function() {{
  if (D.trades.length === 0) return;
  Plotly.newPlot('chart-trade-returns', [
    {{ x: D.trades.map(t => '#' + t.num), y: D.trade_return_pcts, type: 'bar',
       name: 'Return %',
       marker: {{ color: D.trade_return_pcts.map(v => v >= 0 ? '#00e676' : '#ff1744') }},
       text: D.trade_return_pcts.map(v => (v >= 0 ? '+' : '') + v.toFixed(2) + '%'),
       hoverinfo: 'text',
    }},
  ], {{
    ...PLOTLY_LAYOUT,
    yaxis: {{ ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: {{ text: 'Return %', font: {{ size: 11, color: '#606080' }} }} }},
    xaxis: {{ ...PLOTLY_LAYOUT.xaxis, title: {{ text: 'Trade #', font: {{ size: 11, color: '#606080' }} }} }},
    showlegend: false,
    shapes: [{{ type: 'line', y0: 0, y1: 0, x0: '#1', x1: '#' + D.trades.length,
                line: {{ color: '#ffffff20', width: 1 }} }}],
  }}, PLOTLY_CFG);
}})();

// ── Win / Loss Streaks Chart ──────────────────────────
(function() {{
  if (D.streaks.length === 0) return;
  const labels = D.streaks.map((_, i) => 'S' + (i + 1));
  const colors = D.streaks.map(v => v > 0 ? '#00e676' : '#ff1744');
  const texts = D.streaks.map(v => v > 0 ? v + 'W' : Math.abs(v) + 'L');
  Plotly.newPlot('chart-streaks', [
    {{ x: labels, y: D.streaks, type: 'bar', name: 'Streak',
       marker: {{ color: colors }},
       text: texts, textposition: 'outside', textfont: {{ color: colors, size: 11 }},
       hovertext: D.streaks.map(v => v > 0 ? v + ' consecutive wins' : Math.abs(v) + ' consecutive losses'),
       hoverinfo: 'text',
    }},
  ], {{
    ...PLOTLY_LAYOUT,
    yaxis: {{ ...PLOTLY_LAYOUT.yaxis,
              title: {{ text: 'Streak Length', font: {{ size: 11, color: '#606080' }} }},
              zeroline: true, zerolinecolor: '#ffffff20' }},
    xaxis: {{ ...PLOTLY_LAYOUT.xaxis }},
    showlegend: false,
  }}, PLOTLY_CFG);
}})();

// ── Pie Chart ─────────────────────────────────────────
Plotly.newPlot('chart-pie', [
  {{ values: [D.won, D.lost], labels: [`Won (${{D.won}})`, `Lost (${{D.lost}})`],
     type: 'pie', hole: 0.55,
     marker: {{ colors: ['#00e676', '#ff1744'], line: {{ color: '#12122a', width: 3 }} }},
     textinfo: 'percent', textfont: {{ color: '#fff', size: 14 }},
     hoverinfo: 'label+value+percent' }},
], {{
  ...PLOTLY_LAYOUT,
  showlegend: true,
  legend: {{ font: {{ color: '#808090' }} }},
  annotations: [{{ text: `${{D.win_rate}}%<br>Win Rate`, x: 0.5, y: 0.5, font: {{ size: 16, color: '#e0e0e0' }}, showarrow: false }}],
}}, PLOTLY_CFG);

}};  // end _tabInits.trades

// ── Trade Table (enhanced with Return % and Days) ─────
(function() {{
  const t = document.getElementById('trade-table');
  let html = '<thead><tr><th>#</th><th>Entry</th><th>Exit</th><th>Days</th><th>Shares</th><th>Entry $</th><th>Exit $</th><th>Gross P&L</th><th>Comm</th><th>Net P&L</th><th>Return %</th></tr></thead><tbody>';
  D.trades.forEach(tr => {{
    const cls = tr.pnl_net >= 0 ? 'pnl-pos' : 'pnl-neg';
    const gcls = tr.pnl_gross >= 0 ? 'pnl-pos' : 'pnl-neg';
    const rcls = tr.return_pct >= 0 ? 'pnl-pos' : 'pnl-neg';
    html += `<tr>
      <td class="num">${{tr.num}}</td>
      <td>${{tr.entry_date}}</td>
      <td>${{tr.exit_date}}</td>
      <td>${{tr.holding_days}}</td>
      <td>${{tr.size}}</td>
      <td>$${{fmt(tr.entry_price)}}</td>
      <td>$${{fmt(tr.exit_price)}}</td>
      <td class="${{gcls}}">${{pnlSign(tr.pnl_gross)}}$${{fmt(tr.pnl_gross)}}</td>
      <td class="dim">$${{fmt(tr.commission)}}</td>
      <td class="${{cls}}">${{pnlSign(tr.pnl_net)}}$${{fmt(tr.pnl_net)}}</td>
      <td class="${{rcls}}">${{pnlSign(tr.return_pct)}}${{fmt(tr.return_pct)}}%</td>
    </tr>`;
  }});
  html += '</tbody>';
  t.innerHTML = html;
}})();

// ══════════════════════════════════════════════════════
// ── ANALYSIS TAB ──────────────────────────────────────
// ══════════════════════════════════════════════════════

// ── Analysis Cards (6 cards — rendered immediately, no Plotly) ──
(function() {{
  const c = document.getElementById('analysis-cards');
  const fmtRatio = (v) => v !== null ? fmt(v) : 'N/A';
  const ratioColor = (v) => v !== null && v > 0 ? 'green' : v !== null && v <= 0 ? 'red' : 'dim';
  const cards = [
    ['Sharpe Ratio', fmtRatio(D.sharpe), ratioColor(D.sharpe), 'risk-adjusted return'],
    ['Sortino Ratio', fmtRatio(D.sortino), ratioColor(D.sortino), 'downside-adjusted'],
    ['Calmar Ratio', fmtRatio(D.calmar), ratioColor(D.calmar), 'annual ret / max DD'],
    ['Max Drawdown', `${{fmt(D.max_drawdown)}}%`, 'red', 'peak to trough'],
    ['Max DD Duration', `${{D.max_dd_duration}} days`, 'red', 'longest underwater'],
    ['Recovery Factor', D.recovery_factor !== null ? fmt(D.recovery_factor) : 'N/A', D.recovery_factor !== null && D.recovery_factor > 1 ? 'green' : 'red', 'net profit / max DD'],
  ];
  c.innerHTML = cards.map(([l,v,cl,s]) =>
    `<div class="card"><div class="label">${{l}}</div><div class="value ${{cl}}">${{v}}</div><div class="sub">${{s}}</div></div>`
  ).join('');
}})();

// ── Deferred Plotly charts for Analysis tab ───────────
_tabInits.analysis = function() {{

// ── Underwater (Drawdown) Chart ───────────────────────
Plotly.newPlot('chart-underwater', [
  {{ x: D.dates, y: D.drawdown_pct.map(v => -v), type: 'scatter', mode: 'lines',
     name: 'Drawdown', line: {{ color: '#ff1744', width: 1 }},
     fill: 'tozeroy', fillcolor: 'rgba(255,23,68,0.3)' }},
], {{
  ...PLOTLY_LAYOUT,
  yaxis: {{ ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: {{ text: 'Drawdown', font: {{ size: 11, color: '#606080' }} }} }},
  showlegend: false,
  shapes: [{{ type: 'line', y0: 0, y1: 0, x0: D.dates[0], x1: D.dates[D.dates.length-1],
              line: {{ color: '#ffffff20', width: 1 }} }}],
  annotations: [{{ x: D.dates[D.drawdown_pct.indexOf(Math.max(...D.drawdown_pct))],
                    y: -Math.max(...D.drawdown_pct),
                    text: `Max: -${{Math.max(...D.drawdown_pct).toFixed(1)}}%`,
                    font: {{ color: '#ff1744', size: 12 }}, showarrow: true,
                    arrowcolor: '#ff1744', arrowsize: 0.8, ax: 0, ay: -30 }}],
}}, PLOTLY_CFG);

// ── Monthly Returns Heatmap ───────────────────────────
(function() {{
  const container = document.getElementById('heatmap-container');
  if (!D.heatmap_rows || D.heatmap_rows.length === 0) {{
    container.innerHTML = '<div style="color:#606080;padding:20px;text-align:center">Not enough data for heatmap</div>';
    return;
  }}
  const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  let html = '<table class="heatmap"><thead><tr><th>Year</th>';
  monthNames.forEach(m => html += `<th>${{m}}</th>`);
  html += '<th>Annual</th></tr></thead><tbody>';

  function heatColor(v) {{
    if (v === null) return 'background: transparent; color: #303050;';
    const clamped = Math.max(-10, Math.min(10, v));
    const ratio = (clamped + 10) / 20;
    if (v >= 0) {{
      const intensity = Math.min(v / 5, 1);
      const r = Math.round(14 * (1 - intensity));
      const g = Math.round(230 * intensity + 14 * (1 - intensity));
      const b = Math.round(118 * intensity + 36 * (1 - intensity));
      return `background: rgba(${{r}},${{g}},${{b}},0.35); color: #00e676;`;
    }} else {{
      const intensity = Math.min(Math.abs(v) / 5, 1);
      const r = Math.round(255 * intensity + 14 * (1 - intensity));
      const g = Math.round(14 * (1 - intensity));
      const b = Math.round(68 * intensity + 36 * (1 - intensity));
      return `background: rgba(${{r}},${{g}},${{b}},0.35); color: #ff1744;`;
    }}
  }}

  D.heatmap_rows.forEach(row => {{
    html += `<tr><td class="year-label">${{row.year}}</td>`;
    row.months.forEach(v => {{
      if (v === null) {{
        html += '<td style="color:#303050">—</td>';
      }} else {{
        html += `<td style="${{heatColor(v)}}">${{v >= 0 ? '+' : ''}}${{v.toFixed(1)}}%</td>`;
      }}
    }});
    const annStyle = heatColor(row.annual);
    html += `<td style="${{annStyle}}; font-weight:700">${{row.annual >= 0 ? '+' : ''}}${{row.annual.toFixed(1)}}%</td>`;
    html += '</tr>';
  }});

  html += '</tbody></table>';
  container.innerHTML = html;
}})();

// ── Return Distribution Histogram ─────────────────────
(function() {{
  const winReturns = D.trade_return_pcts.filter(v => v >= 0);
  const lossReturns = D.trade_return_pcts.filter(v => v < 0);

  const traces = [];
  if (winReturns.length > 0) {{
    traces.push({{ x: winReturns, type: 'histogram', name: 'Wins', marker: {{ color: '#00e67680' }},
                   xbins: {{ size: D.trade_return_pcts.length > 5 ? undefined : 1 }} }});
  }}
  if (lossReturns.length > 0) {{
    traces.push({{ x: lossReturns, type: 'histogram', name: 'Losses', marker: {{ color: '#ff174480' }},
                   xbins: {{ size: D.trade_return_pcts.length > 5 ? undefined : 1 }} }});
  }}

  const annotations = [];
  const shapes = [
    {{ type: 'line', x0: 0, x1: 0, y0: 0, y1: 1, yref: 'paper',
       line: {{ color: '#ffffff40', width: 1, dash: 'dash' }} }},
  ];
  if (D.mean_return_pct !== 0) {{
    shapes.push({{ type: 'line', x0: D.mean_return_pct, x1: D.mean_return_pct, y0: 0, y1: 1, yref: 'paper',
                   line: {{ color: '#00e5ff', width: 1.5, dash: 'dot' }} }});
    annotations.push({{ x: D.mean_return_pct, y: 1, yref: 'paper', text: `Mean: ${{D.mean_return_pct.toFixed(2)}}%`,
                         font: {{ color: '#00e5ff', size: 11 }}, showarrow: false, yanchor: 'bottom' }});
  }}

  const statParts = [];
  if (D.skew !== null) statParts.push(`Skew: ${{D.skew}}`);
  if (D.kurtosis !== null) statParts.push(`Kurt: ${{D.kurtosis}}`);
  if (statParts.length > 0) {{
    annotations.push({{ x: 1, y: 1, xref: 'paper', yref: 'paper', text: statParts.join(' | '),
                         font: {{ color: '#808090', size: 11 }}, showarrow: false, xanchor: 'right', yanchor: 'top' }});
  }}

  Plotly.newPlot('chart-dist', traces, {{
    ...PLOTLY_LAYOUT,
    barmode: 'overlay',
    xaxis: {{ ...PLOTLY_LAYOUT.xaxis, ticksuffix: '%', title: {{ text: 'Return %', font: {{ size: 11, color: '#606080' }} }} }},
    showlegend: true,
    legend: {{ font: {{ color: '#808090' }} }},
    shapes: shapes,
    annotations: annotations,
  }}, PLOTLY_CFG);
}})();

// ── Rolling Win Rate ──────────────────────────────────
(function() {{
  if (D.rolling_win_rates.length === 0) return;
  const tradeNums = D.rolling_win_rates.map((_, i) => '#' + (i + 1));
  Plotly.newPlot('chart-rolling-wr', [
    {{ x: tradeNums, y: D.rolling_win_rates, type: 'scatter', mode: 'lines+markers',
       name: 'Win Rate', line: {{ color: '#00e5ff', width: 2 }}, marker: {{ size: 5 }},
       fill: 'tozeroy', fillcolor: 'rgba(0,229,255,0.05)' }},
  ], {{
    ...PLOTLY_LAYOUT,
    yaxis: {{ ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', range: [0, 105],
              title: {{ text: 'Win Rate %', font: {{ size: 11, color: '#606080' }} }} }},
    xaxis: {{ ...PLOTLY_LAYOUT.xaxis, title: {{ text: 'Trade #', font: {{ size: 11, color: '#606080' }} }} }},
    showlegend: false,
    shapes: [{{ type: 'line', y0: 50, y1: 50, x0: tradeNums[0], x1: tradeNums[tradeNums.length-1],
                line: {{ color: '#ffea0040', dash: 'dash', width: 1 }} }}],
    annotations: [{{ x: tradeNums[tradeNums.length-1], y: D.rolling_win_rates[D.rolling_win_rates.length-1],
                     text: `${{D.rolling_win_rates[D.rolling_win_rates.length-1]}}%`,
                     font: {{ color: '#00e5ff', size: 12 }}, showarrow: true,
                     arrowcolor: '#00e5ff', ax: 30, ay: -20 }}],
  }}, PLOTLY_CFG);
}})();

}};  // end _tabInits.analysis
</script>
</body>
</html>"""
