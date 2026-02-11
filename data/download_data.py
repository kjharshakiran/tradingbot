"""Download OHLCV data from Yahoo Finance, backed by a SQLite cache."""

import os
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from data.db import CandleStore

# yfinance interval aliases — normalize user-friendly names
_INTERVAL_MAP = {
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "4h": "60m",   # yfinance has no native 4h; we resample from 1h
    "1d": "1d",
    "1wk": "1wk",
}

# Intraday intervals can only go back ~60 days on Yahoo Finance
_INTRADAY = {"15m", "30m", "1h", "4h"}

# How far back yfinance allows intraday data (conservative)
_INTRADAY_LOOKBACK_DAYS = 59


def _to_ms(dt_str: str) -> int:
    """Convert a 'YYYY-MM-DD' string to Unix milliseconds."""
    return int(datetime.strptime(dt_str, "%Y-%m-%d").timestamp() * 1000)


def _df_to_candles(df: pd.DataFrame) -> list[tuple]:
    """Convert a yfinance DataFrame to a list of candle tuples.

    Each tuple: (timestamp_ms, open, high, low, close, volume)
    """
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)

    candles = []
    for ts, row in df.iterrows():
        ms = int(ts.timestamp() * 1000)
        candles.append((ms, row["Open"], row["High"], row["Low"], row["Close"], row["Volume"]))
    return candles


def _fetch_yfinance(symbol: str, start: str, end: str, yf_interval: str) -> pd.DataFrame:
    """Download from yfinance with the given interval."""
    df = yf.download(symbol, start=start, end=end, interval=yf_interval, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    return df


def download(
    symbol: str,
    start: str,
    end: str,
    timeframe: str = "1d",
    force: bool = False,
    cache_dir: str = "data/cache",
) -> tuple[str, str]:
    """Download OHLCV data, using SQLite as the primary cache.

    Returns (csv_path, datetime_format) so the caller knows how to parse dates.
    """
    os.makedirs(cache_dir, exist_ok=True)
    filename = f"{symbol}_{timeframe}_{start}_{end}.csv"
    filepath = os.path.join(cache_dir, filename)

    is_intraday = timeframe in _INTRADAY
    dtfmt = "%Y-%m-%d %H:%M:%S" if is_intraday else "%Y-%m-%d"

    yf_interval = _INTERVAL_MAP.get(timeframe)
    if yf_interval is None:
        raise ValueError(
            f"Unknown timeframe '{timeframe}'. "
            f"Valid: {', '.join(_INTERVAL_MAP.keys())}"
        )

    store = CandleStore()
    start_ms = _to_ms(start)
    end_ms = _to_ms(end)

    try:
        if not force:
            # Check what we already have in the DB
            last_ts = store.last_timestamp(symbol, timeframe)

            if last_ts is not None and last_ts >= end_ms:
                # We have everything — load from DB
                print(f"Loaded from database: {symbol} ({timeframe}) {start}→{end}")
                df = store.load(symbol, timeframe, start_ms, end_ms)
                if not df.empty:
                    df.to_csv(filepath)
                    return filepath, dtfmt

            # Determine what's missing
            if last_ts is not None:
                # We have some data — only fetch from the day after our last candle
                gap_start = datetime.utcfromtimestamp(last_ts / 1000) + timedelta(days=1)
                fetch_start = gap_start.strftime("%Y-%m-%d")
                if fetch_start >= end:
                    # Nothing new to fetch
                    print(f"Loaded from database: {symbol} ({timeframe}) {start}→{end}")
                    df = store.load(symbol, timeframe, start_ms, end_ms)
                    if not df.empty:
                        df.to_csv(filepath)
                        return filepath, dtfmt
                print(f"Incremental update: {symbol} ({timeframe}) {fetch_start}→{end}")
            else:
                fetch_start = start
                print(f"Downloading {symbol} ({timeframe}) from {start} to {end}...")

            # Download from yfinance
            if is_intraday:
                print(f"  Fetching intraday — last 60 days (yfinance limit)...")
                raw = yf.download(symbol, period="60d", interval=yf_interval, auto_adjust=True)
            else:
                raw = _fetch_yfinance(symbol, fetch_start, end, yf_interval)

                # Also try to grab 15m data for recent range (last 59 days)
                cutoff = datetime.utcnow() - timedelta(days=_INTRADAY_LOOKBACK_DAYS)
                fetch_start_dt = datetime.strptime(fetch_start, "%Y-%m-%d")
                end_dt = datetime.strptime(end, "%Y-%m-%d")
                intra_start = max(cutoff, fetch_start_dt)
                if intra_start < end_dt:
                    try:
                        print(f"  Also fetching 15m data for {intra_start.date()}→{end}...")
                        intra_raw = yf.download(
                            symbol, period="60d", interval="15m", auto_adjust=True
                        )
                        if not intra_raw.empty:
                            intra_candles = _df_to_candles(intra_raw)
                            store.upsert(symbol, "15m", intra_candles)
                            print(f"  Stored {len(intra_candles)} candles at 15m resolution")
                    except Exception as e:
                        print(f"  15m fetch skipped: {e}")

            if isinstance(raw.columns, pd.MultiIndex):
                raw.columns = raw.columns.get_level_values(0)
            if raw.index.tz is not None:
                raw.index = raw.index.tz_localize(None)

            if raw.empty:
                raise ValueError(f"No data returned for {symbol} ({timeframe})")

            # Resample to 4h if that's what was requested
            store_tf = timeframe
            if timeframe == "4h":
                raw = raw.resample("4h").agg({
                    "Open": "first", "High": "max", "Low": "min",
                    "Close": "last", "Volume": "sum",
                }).dropna()
                store_tf = "4h"

            candles = _df_to_candles(raw)
            store.upsert(symbol, store_tf, candles)
            print(f"  Stored {len(candles)} candles at {store_tf} resolution")
        else:
            # Force re-download
            print(f"Force downloading {symbol} ({timeframe}) from {start} to {end}...")
            if is_intraday:
                raw = yf.download(symbol, period="60d", interval=yf_interval, auto_adjust=True)
            else:
                raw = _fetch_yfinance(symbol, start, end, yf_interval)

            if isinstance(raw.columns, pd.MultiIndex):
                raw.columns = raw.columns.get_level_values(0)
            if raw.index.tz is not None:
                raw.index = raw.index.tz_localize(None)

            if raw.empty:
                raise ValueError(f"No data returned for {symbol} ({timeframe})")

            if timeframe == "4h":
                raw = raw.resample("4h").agg({
                    "Open": "first", "High": "max", "Low": "min",
                    "Close": "last", "Volume": "sum",
                }).dropna()

            candles = _df_to_candles(raw)
            store.upsert(symbol, timeframe, candles)
            print(f"  Stored {len(candles)} candles")

        # Load the full range from the DB (handles aggregation if needed)
        df = store.load(symbol, timeframe, start_ms, end_ms)

        if df.empty:
            raise ValueError(f"No data in database for {symbol} ({timeframe})")

        df.to_csv(filepath)
        print(f"Exported {len(df)} bars to {filepath}")
        return filepath, dtfmt
    finally:
        store.close()


if __name__ == "__main__":
    from config.loader import load

    cfg = load()
    path, fmt = download(cfg["symbol"], cfg["start_date"], cfg["end_date"], cfg["timeframe"])
    print(f"Data ready at: {path} (format: {fmt})")
