"""SQLite-backed candle store for OHLCV data."""

import os
import sqlite3

import pandas as pd

# Mapping of timeframe labels to pandas resample offsets
_RESAMPLE_MAP = {
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "4h": "4h",
    "1d": "1D",
    "1wk": "1W",
}

# Ordered from finest to coarsest — used to find base data for aggregation
_TF_ORDER = ["15m", "30m", "1h", "4h", "1d", "1wk"]

_OHLCV_AGG = {
    "open": "first",
    "high": "max",
    "low": "min",
    "close": "last",
    "volume": "sum",
}


class CandleStore:
    """Thin wrapper around a SQLite database that stores OHLCV candles."""

    def __init__(self, db_path: str = "data/candles.db"):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candles (
                symbol    TEXT    NOT NULL,
                timeframe TEXT    NOT NULL,
                timestamp INTEGER NOT NULL,
                open      REAL    NOT NULL,
                high      REAL    NOT NULL,
                low       REAL    NOT NULL,
                close     REAL    NOT NULL,
                volume    REAL    NOT NULL,
                PRIMARY KEY (symbol, timeframe, timestamp)
            ) WITHOUT ROWID
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    def upsert(self, symbol: str, timeframe: str, candles: list[tuple]):
        """Batch insert/replace candles.

        Each tuple: (timestamp_ms, open, high, low, close, volume)
        """
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO candles
                (symbol, timeframe, timestamp, open, high, low, close, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [(symbol, timeframe, *c) for c in candles],
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    def load(
        self, symbol: str, timeframe: str, start_ms: int, end_ms: int
    ) -> pd.DataFrame:
        """Load candles, aggregating from finer resolutions when available.

        Returns a DataFrame indexed by datetime with columns:
        Open, High, Low, Close, Volume.
        """
        # Determine which base timeframes are equal or finer than requested
        target_idx = _TF_ORDER.index(timeframe) if timeframe in _TF_ORDER else -1
        base_tfs = _TF_ORDER[: target_idx + 1] if target_idx >= 0 else [timeframe]

        # Query all relevant base data
        placeholders = ",".join("?" for _ in base_tfs)
        rows = self._conn.execute(
            f"""
            SELECT timeframe, timestamp, open, high, low, close, volume
            FROM candles
            WHERE symbol = ?
              AND timeframe IN ({placeholders})
              AND timestamp >= ?
              AND timestamp <= ?
            ORDER BY timestamp
            """,
            [symbol, *base_tfs, start_ms, end_ms],
        ).fetchall()

        if not rows:
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])

        df = pd.DataFrame(rows, columns=["timeframe", "ts", "open", "high", "low", "close", "volume"])
        df["datetime"] = pd.to_datetime(df["ts"], unit="ms")
        df.set_index("datetime", inplace=True)
        df.drop(columns=["ts", "timeframe"], inplace=True)

        # If we already have exact-match data and nothing finer, skip resample
        needs_resample = any(tf != timeframe for tf in df.index.to_series().index) or len(base_tfs) > 1
        # Simpler check: if any row came from a finer TF, resample
        unique_tfs_in_data = set(
            r[0] for r in rows
        )
        needs_resample = unique_tfs_in_data != {timeframe}

        if needs_resample and timeframe in _RESAMPLE_MAP:
            freq = _RESAMPLE_MAP[timeframe]
            df = df.resample(freq).agg(_OHLCV_AGG).dropna()

        # Rename to title case for backtrader compatibility
        df.columns = [c.title() for c in df.columns]
        return df

    # ------------------------------------------------------------------
    def last_timestamp(self, symbol: str, timeframe: str) -> int | None:
        """Return the latest timestamp (ms) stored, or None."""
        row = self._conn.execute(
            """
            SELECT MAX(timestamp) FROM candles
            WHERE symbol = ? AND timeframe = ?
            """,
            (symbol, timeframe),
        ).fetchone()
        return row[0] if row and row[0] is not None else None

    # ------------------------------------------------------------------
    def close(self):
        self._conn.close()
