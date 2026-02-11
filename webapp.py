"""Web-based backtest runner UI.

Start with:  python webapp.py
Open:        http://127.0.0.1:5050
"""

import json
import traceback

from flask import Flask, jsonify, request

from engine.backtest import run as run_backtest
from reports.dashboard import compute_results
from strategies import REGISTRY

app = Flask(__name__)


# ── Helpers ──────────────────────────────────────────────────────────

def _introspect_params(strategy_class) -> list[dict]:
    """Return the strategy's configurable params as a list of dicts."""
    skip = {"printlog", "notifier"}
    result = []
    for name, default,*_ in strategy_class.params._getpairs():
        if name in skip:
            continue
        if default is None or callable(default):
            continue
        if isinstance(default, bool):
            ptype = "bool"
        elif isinstance(default, int):
            ptype = "int"
        elif isinstance(default, float):
            ptype = "float"
        else:
            continue
        result.append({"name": name, "default": default, "type": ptype})
    return result


# ── API Routes ───────────────────────────────────────────────────────

@app.get("/api/strategies")
def api_strategies():
    """Return each strategy's configurable parameters."""
    out = {}
    for name, cls in REGISTRY.items():
        out[name] = _introspect_params(cls)
    return jsonify(out)


@app.post("/api/run")
def api_run():
    """Execute backtest(s) and return dashboard data per symbol."""
    body = request.get_json(force=True)

    strategy_name = body.get("strategy", "")
    if strategy_name not in REGISTRY:
        return jsonify({"error": f"Unknown strategy: {strategy_name}"}), 400
    strategy_class = REGISTRY[strategy_name]

    raw_symbols = body.get("symbols", "AAPL")
    symbols = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()]
    if not symbols:
        return jsonify({"error": "No symbols provided"}), 400

    timeframe = body.get("timeframe", "1d")
    start_date = body.get("start_date", "2020-01-01")
    end_date = body.get("end_date", "2026-02-05")
    initial_cash = float(body.get("initial_cash", 10000))
    commission = float(body.get("commission", 0.01))
    strategy_params = body.get("strategy_params", {})

    results = {}
    for symbol in symbols:
        config = {
            "symbol": symbol,
            "timeframe": timeframe,
            "start_date": start_date,
            "end_date": end_date,
            "initial_cash": initial_cash,
            "commission": commission,
            "strategy_params": strategy_params,
        }
        try:
            strat = run_backtest(config, strategy_class, quiet=True)
            results[symbol] = compute_results(strat, config)
        except Exception:
            results[symbol] = {"error": traceback.format_exc()}

    return jsonify(results)


# ── Main UI ──────────────────────────────────────────────────────────

@app.get("/")
def index():
    return _build_ui_html()


def _build_ui_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Backtest Runner</title>
<script src="https://cdn.plot.ly/plotly-2.35.0.min.js"></script>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { background: #0b0b1a; color: #e0e0e0; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; display: flex; min-height: 100vh; }

/* ── Sidebar ─────────────────────────────────────────── */
.sidebar { width: 300px; min-width: 300px; background: #0f0f25; border-right: 1px solid #1e1e3e; padding: 24px; overflow-y: auto; display: flex; flex-direction: column; gap: 16px; }
.sidebar h2 { font-size: 18px; font-weight: 700; color: #00e5ff; margin-bottom: 4px; }
.sidebar .subtitle { font-size: 12px; color: #606080; margin-bottom: 8px; }
.form-group { display: flex; flex-direction: column; gap: 6px; }
.form-group label { font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #606080; }
.form-group input, .form-group select { background: #12122a; border: 1px solid #1e1e3e; border-radius: 8px; padding: 10px 12px; color: #e0e0e0; font-size: 14px; outline: none; transition: border-color 0.2s; }
.form-group input:focus, .form-group select:focus { border-color: #00e5ff; }
.form-group select { cursor: pointer; }
.params-section { border-top: 1px solid #1e1e3e; padding-top: 12px; }
.params-section h3 { font-size: 12px; text-transform: uppercase; letter-spacing: 1px; color: #808090; margin-bottom: 8px; }
#params-container { display: flex; flex-direction: column; gap: 8px; }
#params-container .param-row { display: flex; align-items: center; gap: 8px; }
#params-container .param-row label { flex: 1; font-size: 13px; color: #a0a0b0; text-transform: none; letter-spacing: 0; }
#params-container .param-row input[type="number"] { width: 80px; background: #12122a; border: 1px solid #1e1e3e; border-radius: 6px; padding: 6px 8px; color: #e0e0e0; font-size: 13px; outline: none; }
#params-container .param-row input[type="number"]:focus { border-color: #00e5ff; }
#params-container .param-row input[type="checkbox"] { width: 18px; height: 18px; accent-color: #00e5ff; cursor: pointer; }
.btn-run { background: linear-gradient(135deg, #00b8d4, #00e5ff); color: #0b0b1a; border: none; border-radius: 10px; padding: 14px; font-size: 16px; font-weight: 700; cursor: pointer; transition: opacity 0.2s; margin-top: auto; letter-spacing: 1px; }
.btn-run:hover { opacity: 0.85; }
.btn-run:disabled { opacity: 0.4; cursor: not-allowed; }

/* ── Main content ────────────────────────────────────── */
.main { flex: 1; overflow-y: auto; display: flex; flex-direction: column; }
.main-header { background: linear-gradient(135deg, #0f0f2a 0%, #1a1a3e 100%); padding: 20px 32px; border-bottom: 1px solid #2a2a4e; }
.main-header h1 { font-size: 20px; font-weight: 700; }
.main-header h1 .sym { color: #00e5ff; }

/* ── Stock tabs ──────────────────────────────────────── */
.stock-tabs { display: flex; gap: 0; background: #0a0a18; border-bottom: 2px solid #1a1a3e; padding: 0 32px; }
.stock-tab { padding: 10px 20px; font-size: 14px; font-weight: 600; color: #606080; cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -2px; transition: all 0.2s; user-select: none; }
.stock-tab:hover { color: #a0a0b0; }
.stock-tab.active { color: #00e5ff; border-bottom-color: #00e5ff; }
.stock-panel { display: none; }
.stock-panel.active { display: block; }

/* ── Dashboard tabs (Overview/Trades/Analysis per stock) */
.dash-tabs { display: flex; gap: 0; background: #0f0f25; border-bottom: 2px solid #1a1a3e; padding: 0 32px; }
.dash-tab { padding: 12px 24px; font-size: 14px; font-weight: 600; color: #606080; cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -2px; transition: all 0.2s; user-select: none; }
.dash-tab:hover { color: #a0a0b0; }
.dash-tab.active { color: #00e5ff; border-bottom-color: #00e5ff; }
.dash-content { display: none; padding: 24px 32px; }
.dash-content.active { display: block; }

/* ── Cards ──────────────────────────────────────────── */
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }
.card { background: #12122a; border: 1px solid #1e1e3e; border-radius: 12px; padding: 18px 20px; }
.card .label { font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #606080; margin-bottom: 6px; }
.card .value { font-size: 24px; font-weight: 700; }
.card .sub { font-size: 12px; color: #606080; margin-top: 4px; }
.green { color: #00e676; }
.red { color: #ff1744; }
.cyan { color: #00e5ff; }
.yellow { color: #ffea00; }
.dim { color: #606080; }

/* ── Chart containers ───────────────────────────────── */
.chart-row { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 16px; }
.chart-row.wide { grid-template-columns: 1fr; }
.chart-box { background: #12122a; border: 1px solid #1e1e3e; border-radius: 12px; padding: 16px; overflow: hidden; }
.chart-box h3 { font-size: 13px; text-transform: uppercase; letter-spacing: 1px; color: #808090; margin-bottom: 12px; }

/* ── Trade table ────────────────────────────────────── */
.trade-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.trade-table th { text-align: left; padding: 10px 12px; color: #606080; font-size: 11px; text-transform: uppercase; letter-spacing: 1px; border-bottom: 1px solid #1e1e3e; }
.trade-table td { padding: 10px 12px; border-bottom: 1px solid #0e0e24; }
.trade-table tr:hover td { background: #16163a; }
.trade-table .num { color: #606080; }
.trade-table .pnl-pos { color: #00e676; font-weight: 600; }
.trade-table .pnl-neg { color: #ff1744; font-weight: 600; }

/* ── Heatmap ────────────────────────────────────────── */
.heatmap { width: 100%; border-collapse: collapse; font-size: 13px; }
.heatmap th { padding: 8px 6px; color: #606080; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; text-align: center; border-bottom: 1px solid #1e1e3e; }
.heatmap td { padding: 8px 6px; text-align: center; font-weight: 600; font-size: 12px; border: 1px solid #0e0e24; }
.heatmap .year-label { color: #808090; font-weight: 700; text-align: left; padding-left: 12px; }

/* ── Loading / empty ────────────────────────────────── */
.loading-overlay { position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(11,11,26,0.85); display: flex; align-items: center; justify-content: center; z-index: 1000; }
.spinner { width: 48px; height: 48px; border: 4px solid #1e1e3e; border-top-color: #00e5ff; border-radius: 50%; animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.empty-state { display: flex; flex-direction: column; align-items: center; justify-content: center; flex: 1; color: #606080; gap: 12px; padding: 80px 32px; }
.empty-state .icon { font-size: 48px; }
.empty-state p { font-size: 15px; }
.error-msg { background: #2a0a0a; border: 1px solid #ff1744; border-radius: 8px; padding: 12px 16px; color: #ff8a80; font-size: 13px; margin-bottom: 16px; white-space: pre-wrap; font-family: monospace; }

/* ── Responsive ─────────────────────────────────────── */
@media (max-width: 900px) {
  body { flex-direction: column; }
  .sidebar { width: 100%; min-width: 100%; flex-direction: row; flex-wrap: wrap; }
  .chart-row { grid-template-columns: 1fr; }
  .cards { grid-template-columns: repeat(2, 1fr); }
}
</style>
</head>
<body>

<!-- ══════════ SIDEBAR ══════════ -->
<div class="sidebar">
  <div>
    <h2>Backtest Runner</h2>
    <div class="subtitle">Configure and run backtests</div>
  </div>

  <div class="form-group">
    <label>Strategy</label>
    <select id="strategy-select"><option value="">Loading...</option></select>
  </div>

  <div class="form-group">
    <label>Symbols (comma-separated)</label>
    <input type="text" id="symbols" value="AAPL" placeholder="AAPL, MSFT, QQQ">
  </div>

  <div class="params-section">
    <h3>Strategy Parameters</h3>
    <div id="params-container"><span class="dim" style="font-size:13px">Select a strategy</span></div>
  </div>

  <div class="form-group">
    <label>Initial Cash</label>
    <input type="number" id="initial-cash" value="10000" step="1000" min="100">
  </div>

  <div class="form-group">
    <label>Commission</label>
    <input type="number" id="commission" value="0.01" step="0.001" min="0">
  </div>

  <div class="form-group">
    <label>Start Date</label>
    <input type="date" id="start-date" value="2020-01-01">
  </div>

  <div class="form-group">
    <label>End Date</label>
    <input type="date" id="end-date" value="2026-02-05">
  </div>

  <div class="form-group">
    <label>Timeframe</label>
    <select id="timeframe">
      <option value="1d" selected>1d (Daily)</option>
      <option value="1wk">1wk (Weekly)</option>
      <option value="1h">1h (Hourly)</option>
      <option value="4h">4h (4-Hour)</option>
      <option value="30m">30m (30-Min)</option>
      <option value="15m">15m (15-Min)</option>
    </select>
  </div>

  <button class="btn-run" id="btn-run" onclick="runBacktest()">RUN</button>
</div>

<!-- ══════════ MAIN ══════════ -->
<div class="main" id="main">
  <div class="main-header">
    <h1><span class="sym">Backtest</span> Runner</h1>
  </div>
  <div class="empty-state" id="empty-state">
    <div class="icon">&#9654;</div>
    <p>Select a strategy, enter symbols, and click <strong>RUN</strong></p>
  </div>
  <div id="results-area" style="display:none">
    <div class="stock-tabs" id="stock-tabs"></div>
    <div id="stock-panels"></div>
  </div>
</div>

<!-- ══════════ LOADING ══════════ -->
<div class="loading-overlay" id="loading" style="display:none">
  <div style="text-align:center">
    <div class="spinner"></div>
    <div style="margin-top:16px;color:#808090;font-size:14px" id="loading-text">Running backtest...</div>
  </div>
</div>

<script>
// ── Globals ──────────────────────────────────────────────
let strategiesData = {};

const fmt = (v, d=2) => v != null ? v.toLocaleString(undefined, {minimumFractionDigits:d, maximumFractionDigits:d}) : 'N/A';
const pnlClass = v => v >= 0 ? 'green' : 'red';
const pnlSign = v => v >= 0 ? '+' : '';

const PLOTLY_LAYOUT = {
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: '#0e0e24',
  font: { color: '#808090', size: 11 },
  margin: { l: 50, r: 20, t: 10, b: 40 },
  xaxis: { gridcolor: '#1a1a3e', zerolinecolor: '#1a1a3e' },
  yaxis: { gridcolor: '#1a1a3e', zerolinecolor: '#1a1a3e' },
};
const PLOTLY_CFG = { displayModeBar: false, responsive: true };

// ── Load strategies on page load ─────────────────────────
fetch('/api/strategies')
  .then(r => r.json())
  .then(data => {
    strategiesData = data;
    const sel = document.getElementById('strategy-select');
    sel.innerHTML = '';
    const names = Object.keys(data).sort();
    names.forEach(name => {
      const opt = document.createElement('option');
      opt.value = name;
      opt.textContent = name;
      sel.appendChild(opt);
    });
    sel.addEventListener('change', renderParams);
    if (names.length > 0) renderParams();
  });

function renderParams() {
  const name = document.getElementById('strategy-select').value;
  const container = document.getElementById('params-container');
  const params = strategiesData[name] || [];
  if (params.length === 0) {
    container.innerHTML = '<span class="dim" style="font-size:13px">No configurable parameters</span>';
    return;
  }
  container.innerHTML = params.map(p => {
    if (p.type === 'bool') {
      return `<div class="param-row">
        <label>${p.name}</label>
        <input type="checkbox" data-param="${p.name}" ${p.default ? 'checked' : ''}>
      </div>`;
    }
    const step = p.type === 'float' ? '0.1' : '1';
    return `<div class="param-row">
      <label>${p.name}</label>
      <input type="number" data-param="${p.name}" data-type="${p.type}" value="${p.default}" step="${step}">
    </div>`;
  }).join('');
}

// ── Run backtest ─────────────────────────────────────────
function runBacktest() {
  const strategy = document.getElementById('strategy-select').value;
  if (!strategy) return;

  const symbols = document.getElementById('symbols').value.trim();
  if (!symbols) { alert('Enter at least one symbol'); return; }

  // Gather strategy params
  const strategyParams = {};
  document.querySelectorAll('#params-container [data-param]').forEach(el => {
    const name = el.dataset.param;
    if (el.type === 'checkbox') {
      strategyParams[name] = el.checked;
    } else if (el.dataset.type === 'float') {
      strategyParams[name] = parseFloat(el.value);
    } else {
      strategyParams[name] = parseInt(el.value, 10);
    }
  });

  const payload = {
    strategy,
    symbols,
    timeframe: document.getElementById('timeframe').value,
    start_date: document.getElementById('start-date').value,
    end_date: document.getElementById('end-date').value,
    initial_cash: parseFloat(document.getElementById('initial-cash').value),
    commission: parseFloat(document.getElementById('commission').value),
    strategy_params: strategyParams,
  };

  // Show loading
  document.getElementById('loading').style.display = 'flex';
  document.getElementById('btn-run').disabled = true;
  const symbolList = symbols.split(',').map(s => s.trim().toUpperCase()).filter(Boolean);
  document.getElementById('loading-text').textContent = `Running ${strategy} on ${symbolList.join(', ')}...`;

  fetch('/api/run', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) })
    .then(r => r.json())
    .then(data => {
      document.getElementById('loading').style.display = 'none';
      document.getElementById('btn-run').disabled = false;
      renderResults(data, strategy);
    })
    .catch(err => {
      document.getElementById('loading').style.display = 'none';
      document.getElementById('btn-run').disabled = false;
      alert('Error: ' + err.message);
    });
}

// ── Render results ───────────────────────────────────────
function renderResults(data, strategyName) {
  document.getElementById('empty-state').style.display = 'none';
  const resultsArea = document.getElementById('results-area');
  resultsArea.style.display = 'block';

  // Reset deferred rendering state so new runs always re-render
  window._deferredInits = {};
  window._deferredReady = {};

  const stockTabs = document.getElementById('stock-tabs');
  const stockPanels = document.getElementById('stock-panels');
  stockTabs.innerHTML = '';
  stockPanels.innerHTML = '';

  const symbols = Object.keys(data);
  symbols.forEach((sym, idx) => {
    // Stock tab
    const tab = document.createElement('div');
    tab.className = 'stock-tab' + (idx === 0 ? ' active' : '');
    tab.textContent = sym;
    tab.onclick = () => switchStock(sym);
    stockTabs.appendChild(tab);

    // Stock panel
    const panel = document.createElement('div');
    panel.className = 'stock-panel' + (idx === 0 ? ' active' : '');
    panel.id = 'stock-' + sym;

    const D = data[sym];
    if (D.error) {
      panel.innerHTML = `<div style="padding:24px 32px"><div class="error-msg">${escapeHtml(D.error)}</div></div>`;
    } else {
      panel.innerHTML = buildDashboardHTML(sym, D);
    }
    stockPanels.appendChild(panel);
  });

  // Render charts for first symbol
  if (symbols.length > 0 && !data[symbols[0]].error) {
    renderDashboard(symbols[0], data[symbols[0]]);
  }

  // Store data for lazy chart rendering
  window._resultData = data;
}

function switchStock(sym) {
  document.querySelectorAll('.stock-tab').forEach(t => t.classList.toggle('active', t.textContent === sym));
  document.querySelectorAll('.stock-panel').forEach(p => p.classList.toggle('active', p.id === 'stock-' + sym));
  // Render charts if not yet done
  const panel = document.getElementById('stock-' + sym);
  if (!panel.dataset.rendered && window._resultData[sym] && !window._resultData[sym].error) {
    renderDashboard(sym, window._resultData[sym]);
  }
  // Resize any existing charts
  panel.querySelectorAll('.js-plotly-plot').forEach(p => Plotly.Plots.resize(p));
}

function switchDash(sym, tabName, el) {
  const panel = document.getElementById('stock-' + sym);
  panel.querySelectorAll('.dash-tab').forEach(t => t.classList.remove('active'));
  panel.querySelectorAll('.dash-content').forEach(t => t.classList.remove('active'));
  el.classList.add('active');
  const content = document.getElementById(`dash-${sym}-${tabName}`);
  content.classList.add('active');
  // Lazy-render deferred charts
  const key = sym + '-' + tabName;
  if (window._deferredInits && window._deferredInits[key] && !window._deferredReady[key]) {
    window._deferredReady[key] = true;
    window._deferredInits[key]();
  }
  requestAnimationFrame(() => {
    content.querySelectorAll('.js-plotly-plot').forEach(p => Plotly.Plots.resize(p));
  });
}

function escapeHtml(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}

// ── Build dashboard HTML structure per stock ──────────────
function buildDashboardHTML(sym, D) {
  return `
<div class="dash-tabs">
  <div class="dash-tab active" onclick="switchDash('${sym}','overview',this)">Overview</div>
  <div class="dash-tab" onclick="switchDash('${sym}','trades',this)">Trades</div>
  <div class="dash-tab" onclick="switchDash('${sym}','analysis',this)">Analysis</div>
</div>

<!-- OVERVIEW -->
<div id="dash-${sym}-overview" class="dash-content active">
  <div class="cards" id="cards-ov-${sym}"></div>
  <div class="chart-row wide"><div class="chart-box"><h3>Equity Curve</h3><div id="ch-equity-${sym}" style="height:340px"></div></div></div>
  <div class="chart-row">
    <div class="chart-box"><h3>Profit / Loss</h3><div id="ch-pnl-${sym}" style="height:240px"></div></div>
    <div class="chart-box"><h3>Monthly Returns</h3><div id="ch-monthly-${sym}" style="height:240px"></div></div>
  </div>
</div>

<!-- TRADES -->
<div id="dash-${sym}-trades" class="dash-content">
  <div class="cards" id="cards-tr-${sym}"></div>
  <div class="chart-row wide"><div class="chart-box"><h3>Price Chart with Trade Signals</h3><div id="ch-price-${sym}" style="height:400px"></div></div></div>
  <div class="chart-row">
    <div class="chart-box"><h3>Trade Returns (%)</h3><div id="ch-treturns-${sym}" style="height:300px"></div></div>
    <div class="chart-box"><h3>Holding Period vs Return</h3><div id="ch-scatter-${sym}" style="height:300px"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h3>Win / Loss Streaks</h3><div id="ch-streaks-${sym}" style="height:300px"></div></div>
    <div class="chart-box"><h3>Win / Loss</h3><div id="ch-pie-${sym}" style="height:300px"></div></div>
  </div>
  <div class="chart-box" style="margin-top:16px"><h3>Trade Log</h3><div style="overflow-x:auto"><table class="trade-table" id="tbl-${sym}"></table></div></div>
</div>

<!-- ANALYSIS -->
<div id="dash-${sym}-analysis" class="dash-content">
  <div class="cards" id="cards-an-${sym}"></div>
  <div class="chart-row wide"><div class="chart-box"><h3>Underwater (Drawdown) Chart</h3><div id="ch-underwater-${sym}" style="height:300px"></div></div></div>
  <div class="chart-row wide"><div class="chart-box"><h3>Monthly Returns Heatmap</h3><div id="heatmap-${sym}" style="overflow-x:auto"></div></div></div>
  <div class="chart-row">
    <div class="chart-box"><h3>Return Distribution (%)</h3><div id="ch-dist-${sym}" style="height:300px"></div></div>
    <div class="chart-box"><h3>Rolling Win Rate (trailing 5 trades)</h3><div id="ch-rollwr-${sym}" style="height:300px"></div></div>
  </div>
</div>`;
}

// ── Render all charts for a stock ────────────────────────
function renderDashboard(sym, D) {
  const panel = document.getElementById('stock-' + sym);
  panel.dataset.rendered = '1';

  // ── Overview cards ──
  const ovCards = document.getElementById('cards-ov-' + sym);
  ovCards.innerHTML = [
    ['Net P&L', `${pnlSign(D.total_pnl)}$${fmt(D.total_pnl)}`, pnlClass(D.total_pnl), `${pnlSign(D.total_return)}${fmt(D.total_return)}%`],
    ['Final Value', `$${fmt(D.final_value)}`, 'cyan', `from $${fmt(D.initial_cash)}`],
    ['Win Rate', `${D.win_rate}%`, D.win_rate > 50 ? 'green' : 'yellow', `${D.won}W / ${D.lost}L of ${D.total_trades}`],
    ['Sharpe Ratio', D.sharpe !== null ? fmt(D.sharpe) : 'N/A', D.sharpe > 0 ? 'green' : 'red', 'risk-adjusted return'],
    ['Max Drawdown', `${fmt(D.max_drawdown)}%`, 'red', 'peak to trough'],
    ['Profit Factor', D.profit_factor !== null ? fmt(D.profit_factor) : '\u221e', D.profit_factor > 1 ? 'green' : 'red', 'gross profit / loss'],
  ].map(([l,v,cl,s]) => `<div class="card"><div class="label">${l}</div><div class="value ${cl}">${v}</div><div class="sub">${s}</div></div>`).join('');

  // ── Equity chart ──
  Plotly.newPlot('ch-equity-' + sym, [
    { x: D.dates, y: D.equity, type: 'scatter', mode: 'lines', name: 'Portfolio',
      line: { color: '#00e5ff', width: 2 }, fill: 'tozeroy', fillcolor: 'rgba(0,229,255,0.05)' },
    { x: D.dates, y: D.peak, type: 'scatter', mode: 'lines', name: 'Peak',
      line: { color: '#ffffff20', width: 1, dash: 'dot' } },
  ], {
    ...PLOTLY_LAYOUT,
    yaxis: { ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: ',.0f' },
    showlegend: false,
    shapes: [{ type: 'line', y0: D.initial_cash, y1: D.initial_cash, x0: D.dates[0], x1: D.dates[D.dates.length-1],
               line: { color: '#ffea0040', dash: 'dash', width: 1 } }],
  }, PLOTLY_CFG);

  // ── P&L chart ──
  Plotly.newPlot('ch-pnl-' + sym, [
    { x: D.dates, y: D.pnl_series.map(v => Math.max(0, v)), type: 'scatter', mode: 'lines',
      name: 'Profit', line: { color: '#00e676', width: 0 }, fill: 'tozeroy', fillcolor: 'rgba(0,230,118,0.25)' },
    { x: D.dates, y: D.pnl_series.map(v => Math.min(0, v)), type: 'scatter', mode: 'lines',
      name: 'Loss', line: { color: '#ff1744', width: 0 }, fill: 'tozeroy', fillcolor: 'rgba(255,23,68,0.25)' },
    { x: D.dates, y: D.pnl_series, type: 'scatter', mode: 'lines',
      name: 'P&L', line: { color: '#00e5ff', width: 1.5 }, showlegend: false },
  ], {
    ...PLOTLY_LAYOUT,
    yaxis: { ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: '+,.0f' },
    showlegend: false,
    shapes: [{ type: 'line', y0: 0, y1: 0, x0: D.dates[0], x1: D.dates[D.dates.length-1],
               line: { color: '#ffffff20', width: 1 } }],
  }, PLOTLY_CFG);

  // ── Monthly returns ──
  Plotly.newPlot('ch-monthly-' + sym, [
    { x: D.month_labels, y: D.month_returns, type: 'bar', name: 'Return',
      marker: { color: D.month_returns.map(v => v >= 0 ? '#00e676' : '#ff1744') } },
  ], {
    ...PLOTLY_LAYOUT,
    yaxis: { ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%' },
    showlegend: false,
  }, PLOTLY_CFG);

  // ── Trades cards (immediate) ──
  const trCards = document.getElementById('cards-tr-' + sym);
  trCards.innerHTML = [
    ['Total Trades', D.total_trades, 'cyan', `${D.won}W / ${D.lost}L`],
    ['Win Rate', `${D.win_rate}%`, D.win_rate > 50 ? 'green' : 'yellow', `${D.won} of ${D.total_trades} trades`],
    ['Payoff Ratio', D.payoff_ratio !== null ? fmt(D.payoff_ratio) : 'N/A', D.payoff_ratio > 1 ? 'green' : 'red', 'avg win / avg loss'],
    ['Expectancy', `${pnlSign(D.expectancy)}$${fmt(D.expectancy)}`, pnlClass(D.expectancy), 'per trade'],
    ['Avg Holding', `${D.avg_holding} days`, 'cyan', 'trade duration'],
    ['Best / Worst', `${pnlSign(D.largest_win)}$${fmt(D.largest_win)}`, 'green', `worst: $${fmt(D.largest_loss)}`],
  ].map(([l,v,cl,s]) => `<div class="card"><div class="label">${l}</div><div class="value ${cl}">${v}</div><div class="sub">${s}</div></div>`).join('');

  // ── Trade table (immediate) ──
  const tbl = document.getElementById('tbl-' + sym);
  let thtml = '<thead><tr><th>#</th><th>Entry</th><th>Exit</th><th>Days</th><th>Shares</th><th>Entry $</th><th>Exit $</th><th>Gross P&L</th><th>Comm</th><th>Net P&L</th><th>Return %</th></tr></thead><tbody>';
  D.trades.forEach(tr => {
    const cls = tr.pnl_net >= 0 ? 'pnl-pos' : 'pnl-neg';
    const gcls = tr.pnl_gross >= 0 ? 'pnl-pos' : 'pnl-neg';
    const rcls = tr.return_pct >= 0 ? 'pnl-pos' : 'pnl-neg';
    thtml += `<tr>
      <td class="num">${tr.num}</td><td>${tr.entry_date}</td><td>${tr.exit_date}</td>
      <td>${tr.holding_days}</td><td>${tr.size}</td><td>$${fmt(tr.entry_price)}</td><td>$${fmt(tr.exit_price)}</td>
      <td class="${gcls}">${pnlSign(tr.pnl_gross)}$${fmt(tr.pnl_gross)}</td>
      <td class="dim">$${fmt(tr.commission)}</td>
      <td class="${cls}">${pnlSign(tr.pnl_net)}$${fmt(tr.pnl_net)}</td>
      <td class="${rcls}">${pnlSign(tr.return_pct)}${fmt(tr.return_pct)}%</td></tr>`;
  });
  thtml += '</tbody>';
  tbl.innerHTML = thtml;

  // ── Analysis cards (immediate) ──
  const anCards = document.getElementById('cards-an-' + sym);
  const fmtRatio = (v) => v !== null ? fmt(v) : 'N/A';
  const ratioColor = (v) => v !== null && v > 0 ? 'green' : v !== null && v <= 0 ? 'red' : 'dim';
  anCards.innerHTML = [
    ['Sharpe Ratio', fmtRatio(D.sharpe), ratioColor(D.sharpe), 'risk-adjusted return'],
    ['Sortino Ratio', fmtRatio(D.sortino), ratioColor(D.sortino), 'downside-adjusted'],
    ['Calmar Ratio', fmtRatio(D.calmar), ratioColor(D.calmar), 'annual ret / max DD'],
    ['Max Drawdown', `${fmt(D.max_drawdown)}%`, 'red', 'peak to trough'],
    ['Max DD Duration', `${D.max_dd_duration} days`, 'red', 'longest underwater'],
    ['Recovery Factor', D.recovery_factor !== null ? fmt(D.recovery_factor) : 'N/A', D.recovery_factor !== null && D.recovery_factor > 1 ? 'green' : 'red', 'net profit / max DD'],
  ].map(([l,v,cl,s]) => `<div class="card"><div class="label">${l}</div><div class="value ${cl}">${v}</div><div class="sub">${s}</div></div>`).join('');

  // ── Deferred: Trades tab charts ──
  window._deferredInits[sym + '-trades'] = function() {
    // Price chart with signals
    const priceTraces = [
      { x: D.dates, y: D.closes, type: 'scatter', mode: 'lines', name: D.symbol,
        line: { color: '#00e5ff', width: 1.5 } },
    ];
    if (D.trades.length > 0) {
      priceTraces.push({
        x: D.trades.map(t => t.entry_date), y: D.trades.map(t => t.entry_price),
        mode: 'markers', type: 'scatter', name: 'Buy',
        marker: { symbol: 'triangle-up', size: 12, color: '#00e676', line: { width: 1, color: '#00e676' } },
        text: D.trades.map(t => `#${t.num} Buy @ $${fmt(t.entry_price)}`), hoverinfo: 'text',
      });
      priceTraces.push({
        x: D.trades.map(t => t.exit_date), y: D.trades.map(t => t.exit_price),
        mode: 'markers', type: 'scatter', name: 'Sell',
        marker: { symbol: 'triangle-down', size: 12, color: '#ff1744', line: { width: 1, color: '#ff1744' } },
        text: D.trades.map(t => `#${t.num} Sell @ $${fmt(t.exit_price)} (${pnlSign(t.pnl_net)}$${fmt(t.pnl_net)})`), hoverinfo: 'text',
      });
      D.trades.forEach(t => {
        priceTraces.push({
          x: [t.entry_date, t.exit_date], y: [t.entry_price, t.exit_price],
          mode: 'lines', type: 'scatter',
          line: { color: t.pnl_net >= 0 ? 'rgba(0,230,118,0.3)' : 'rgba(255,23,68,0.3)', width: 8 },
          showlegend: false, hoverinfo: 'skip',
        });
      });
    }
    Plotly.newPlot('ch-price-' + sym, priceTraces, {
      ...PLOTLY_LAYOUT,
      yaxis: { ...PLOTLY_LAYOUT.yaxis, tickprefix: '$', tickformat: ',.2f',
               title: { text: D.symbol, font: { size: 12, color: '#606080' } } },
      showlegend: true, legend: { font: { color: '#808090' }, orientation: 'h', y: 1.08 },
    }, PLOTLY_CFG);

    // Trade returns bar
    if (D.trades.length > 0) {
      Plotly.newPlot('ch-treturns-' + sym, [
        { x: D.trades.map(t => '#' + t.num), y: D.trade_return_pcts, type: 'bar', name: 'Return %',
          marker: { color: D.trade_return_pcts.map(v => v >= 0 ? '#00e676' : '#ff1744') },
          text: D.trade_return_pcts.map(v => (v >= 0 ? '+' : '') + v.toFixed(2) + '%'), hoverinfo: 'text' },
      ], {
        ...PLOTLY_LAYOUT,
        yaxis: { ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: { text: 'Return %', font: { size: 11, color: '#606080' } } },
        xaxis: { ...PLOTLY_LAYOUT.xaxis, title: { text: 'Trade #', font: { size: 11, color: '#606080' } } },
        showlegend: false,
      }, PLOTLY_CFG);
    }

    // Scatter
    if (D.trades.length > 0) {
      const wins = D.trades.filter(t => t.pnl_net >= 0);
      const losses = D.trades.filter(t => t.pnl_net < 0);
      const maxAbsRet = Math.max(...D.trade_return_pcts.map(Math.abs), 1);
      const sizeScale = (r) => Math.max(6, Math.min(30, Math.abs(r) / maxAbsRet * 25 + 5));
      const scTraces = [];
      if (wins.length > 0) {
        scTraces.push({
          x: wins.map(t => t.holding_days), y: wins.map(t => t.return_pct),
          mode: 'markers', type: 'scatter', name: 'Wins',
          marker: { color: '#00e676', opacity: 0.7, size: wins.map(t => sizeScale(t.return_pct)), line: { color: '#00e67640', width: 1 } },
          text: wins.map(t => `#${t.num}: ${t.return_pct.toFixed(2)}% (${t.holding_days}d)`), hoverinfo: 'text',
        });
      }
      if (losses.length > 0) {
        scTraces.push({
          x: losses.map(t => t.holding_days), y: losses.map(t => t.return_pct),
          mode: 'markers', type: 'scatter', name: 'Losses',
          marker: { color: '#ff1744', opacity: 0.7, size: losses.map(t => sizeScale(t.return_pct)), line: { color: '#ff174440', width: 1 } },
          text: losses.map(t => `#${t.num}: ${t.return_pct.toFixed(2)}% (${t.holding_days}d)`), hoverinfo: 'text',
        });
      }
      Plotly.newPlot('ch-scatter-' + sym, scTraces, {
        ...PLOTLY_LAYOUT,
        xaxis: { ...PLOTLY_LAYOUT.xaxis, title: { text: 'Days Held', font: { size: 11, color: '#606080' } } },
        yaxis: { ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: { text: 'Return %', font: { size: 11, color: '#606080' } } },
        showlegend: true, legend: { font: { color: '#808090' }, x: 1, xanchor: 'right', y: 1 },
        shapes: [{ type: 'line', y0: 0, y1: 0, x0: 0, x1: Math.max(...D.holding_days, 1),
                   line: { color: '#ffffff20', width: 1, dash: 'dash' } }],
      }, PLOTLY_CFG);
    }

    // Streaks
    if (D.streaks.length > 0) {
      const labels = D.streaks.map((_, i) => 'S' + (i + 1));
      const colors = D.streaks.map(v => v > 0 ? '#00e676' : '#ff1744');
      const texts = D.streaks.map(v => v > 0 ? v + 'W' : Math.abs(v) + 'L');
      Plotly.newPlot('ch-streaks-' + sym, [
        { x: labels, y: D.streaks, type: 'bar', name: 'Streak',
          marker: { color: colors },
          text: texts, textposition: 'outside', textfont: { color: colors, size: 11 },
          hovertext: D.streaks.map(v => v > 0 ? v + ' consecutive wins' : Math.abs(v) + ' consecutive losses'),
          hoverinfo: 'text' },
      ], {
        ...PLOTLY_LAYOUT,
        yaxis: { ...PLOTLY_LAYOUT.yaxis, title: { text: 'Streak Length', font: { size: 11, color: '#606080' } }, zeroline: true, zerolinecolor: '#ffffff20' },
        showlegend: false,
      }, PLOTLY_CFG);
    }

    // Pie
    Plotly.newPlot('ch-pie-' + sym, [
      { values: [D.won, D.lost], labels: [`Won (${D.won})`, `Lost (${D.lost})`],
        type: 'pie', hole: 0.55,
        marker: { colors: ['#00e676', '#ff1744'], line: { color: '#12122a', width: 3 } },
        textinfo: 'percent', textfont: { color: '#fff', size: 14 }, hoverinfo: 'label+value+percent' },
    ], {
      ...PLOTLY_LAYOUT, showlegend: true, legend: { font: { color: '#808090' } },
      annotations: [{ text: `${D.win_rate}%<br>Win Rate`, x: 0.5, y: 0.5, font: { size: 16, color: '#e0e0e0' }, showarrow: false }],
    }, PLOTLY_CFG);
  };

  // ── Deferred: Analysis tab charts ──
  window._deferredInits[sym + '-analysis'] = function() {
    // Underwater
    Plotly.newPlot('ch-underwater-' + sym, [
      { x: D.dates, y: D.drawdown_pct.map(v => -v), type: 'scatter', mode: 'lines',
        name: 'Drawdown', line: { color: '#ff1744', width: 1 },
        fill: 'tozeroy', fillcolor: 'rgba(255,23,68,0.3)' },
    ], {
      ...PLOTLY_LAYOUT,
      yaxis: { ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', title: { text: 'Drawdown', font: { size: 11, color: '#606080' } } },
      showlegend: false,
      shapes: [{ type: 'line', y0: 0, y1: 0, x0: D.dates[0], x1: D.dates[D.dates.length-1], line: { color: '#ffffff20', width: 1 } }],
      annotations: [{ x: D.dates[D.drawdown_pct.indexOf(Math.max(...D.drawdown_pct))],
                       y: -Math.max(...D.drawdown_pct),
                       text: `Max: -${Math.max(...D.drawdown_pct).toFixed(1)}%`,
                       font: { color: '#ff1744', size: 12 }, showarrow: true, arrowcolor: '#ff1744', arrowsize: 0.8, ax: 0, ay: -30 }],
    }, PLOTLY_CFG);

    // Heatmap
    const hmContainer = document.getElementById('heatmap-' + sym);
    if (D.heatmap_rows && D.heatmap_rows.length > 0) {
      const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
      let hm = '<table class="heatmap"><thead><tr><th>Year</th>';
      monthNames.forEach(m => hm += `<th>${m}</th>`);
      hm += '<th>Annual</th></tr></thead><tbody>';
      function heatColor(v) {
        if (v === null) return 'background: transparent; color: #303050;';
        if (v >= 0) {
          const intensity = Math.min(v / 5, 1);
          const r = Math.round(14 * (1 - intensity));
          const g = Math.round(230 * intensity + 14 * (1 - intensity));
          const b = Math.round(118 * intensity + 36 * (1 - intensity));
          return `background: rgba(${r},${g},${b},0.35); color: #00e676;`;
        } else {
          const intensity = Math.min(Math.abs(v) / 5, 1);
          const r = Math.round(255 * intensity + 14 * (1 - intensity));
          const g = Math.round(14 * (1 - intensity));
          const b = Math.round(68 * intensity + 36 * (1 - intensity));
          return `background: rgba(${r},${g},${b},0.35); color: #ff1744;`;
        }
      }
      D.heatmap_rows.forEach(row => {
        hm += `<tr><td class="year-label">${row.year}</td>`;
        row.months.forEach(v => {
          if (v === null) { hm += '<td style="color:#303050">\u2014</td>'; }
          else { hm += `<td style="${heatColor(v)}">${v >= 0 ? '+' : ''}${v.toFixed(1)}%</td>`; }
        });
        const annStyle = heatColor(row.annual);
        hm += `<td style="${annStyle}; font-weight:700">${row.annual >= 0 ? '+' : ''}${row.annual.toFixed(1)}%</td></tr>`;
      });
      hm += '</tbody></table>';
      hmContainer.innerHTML = hm;
    } else {
      hmContainer.innerHTML = '<div style="color:#606080;padding:20px;text-align:center">Not enough data for heatmap</div>';
    }

    // Return distribution
    const winReturns = D.trade_return_pcts.filter(v => v >= 0);
    const lossReturns = D.trade_return_pcts.filter(v => v < 0);
    const distTraces = [];
    if (winReturns.length > 0) distTraces.push({ x: winReturns, type: 'histogram', name: 'Wins', marker: { color: '#00e67680' } });
    if (lossReturns.length > 0) distTraces.push({ x: lossReturns, type: 'histogram', name: 'Losses', marker: { color: '#ff174480' } });
    const distAnnotations = [];
    const distShapes = [{ type: 'line', x0: 0, x1: 0, y0: 0, y1: 1, yref: 'paper', line: { color: '#ffffff40', width: 1, dash: 'dash' } }];
    if (D.mean_return_pct !== 0) {
      distShapes.push({ type: 'line', x0: D.mean_return_pct, x1: D.mean_return_pct, y0: 0, y1: 1, yref: 'paper', line: { color: '#00e5ff', width: 1.5, dash: 'dot' } });
      distAnnotations.push({ x: D.mean_return_pct, y: 1, yref: 'paper', text: `Mean: ${D.mean_return_pct.toFixed(2)}%`, font: { color: '#00e5ff', size: 11 }, showarrow: false, yanchor: 'bottom' });
    }
    const statParts = [];
    if (D.skew !== null) statParts.push(`Skew: ${D.skew}`);
    if (D.kurtosis !== null) statParts.push(`Kurt: ${D.kurtosis}`);
    if (statParts.length > 0) {
      distAnnotations.push({ x: 1, y: 1, xref: 'paper', yref: 'paper', text: statParts.join(' | '), font: { color: '#808090', size: 11 }, showarrow: false, xanchor: 'right', yanchor: 'top' });
    }
    Plotly.newPlot('ch-dist-' + sym, distTraces, {
      ...PLOTLY_LAYOUT, barmode: 'overlay',
      xaxis: { ...PLOTLY_LAYOUT.xaxis, ticksuffix: '%', title: { text: 'Return %', font: { size: 11, color: '#606080' } } },
      showlegend: true, legend: { font: { color: '#808090' } }, shapes: distShapes, annotations: distAnnotations,
    }, PLOTLY_CFG);

    // Rolling win rate
    if (D.rolling_win_rates.length > 0) {
      const tradeNums = D.rolling_win_rates.map((_, i) => '#' + (i + 1));
      Plotly.newPlot('ch-rollwr-' + sym, [
        { x: tradeNums, y: D.rolling_win_rates, type: 'scatter', mode: 'lines+markers',
          name: 'Win Rate', line: { color: '#00e5ff', width: 2 }, marker: { size: 5 },
          fill: 'tozeroy', fillcolor: 'rgba(0,229,255,0.05)' },
      ], {
        ...PLOTLY_LAYOUT,
        yaxis: { ...PLOTLY_LAYOUT.yaxis, ticksuffix: '%', range: [0, 105], title: { text: 'Win Rate %', font: { size: 11, color: '#606080' } } },
        xaxis: { ...PLOTLY_LAYOUT.xaxis, title: { text: 'Trade #', font: { size: 11, color: '#606080' } } },
        showlegend: false,
        shapes: [{ type: 'line', y0: 50, y1: 50, x0: tradeNums[0], x1: tradeNums[tradeNums.length-1], line: { color: '#ffea0040', dash: 'dash', width: 1 } }],
        annotations: [{ x: tradeNums[tradeNums.length-1], y: D.rolling_win_rates[D.rolling_win_rates.length-1],
                         text: `${D.rolling_win_rates[D.rolling_win_rates.length-1]}%`,
                         font: { color: '#00e5ff', size: 12 }, showarrow: true, arrowcolor: '#00e5ff', ax: 30, ay: -20 }],
      }, PLOTLY_CFG);
    }
  };
}
</script>
</body>
</html>"""


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
