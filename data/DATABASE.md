# Candle Database

OHLCV data is stored in a SQLite database at `data/candles.db`.

## How It Works

- Data is downloaded from Yahoo Finance via `yfinance`
- Candles are stored at their **base resolution** (the timeframe they were fetched at)
- For daily requests, 15-minute data is also fetched for the last ~60 days
- When loading, finer-resolution data is **aggregated up** to the requested timeframe
- The database acts as the primary cache — CSV files in `data/cache/` are re-exported from it

## Incremental Updates

On each `download()` call:

1. Check the latest timestamp in the DB for the (symbol, timeframe) pair
2. If the DB already covers the full requested range, load directly (no network call)
3. If there's a gap, only fetch the missing date range from yfinance
4. New candles are upserted (`INSERT OR REPLACE`) so incomplete last candles get corrected

## Schema

```sql
CREATE TABLE candles (
    symbol    TEXT    NOT NULL,
    timeframe TEXT    NOT NULL,   -- '15m', '1d', etc.
    timestamp INTEGER NOT NULL,   -- Unix milliseconds
    open      REAL    NOT NULL,
    high      REAL    NOT NULL,
    low       REAL    NOT NULL,
    close     REAL    NOT NULL,
    volume    REAL    NOT NULL,
    PRIMARY KEY (symbol, timeframe, timestamp)
) WITHOUT ROWID;
```

## Inspecting the Database

```bash
# Open the database
sqlite3 data/candles.db

# See what's stored
SELECT symbol, timeframe, COUNT(*),
       datetime(MIN(timestamp)/1000, 'unixepoch') AS first,
       datetime(MAX(timestamp)/1000, 'unixepoch') AS last
FROM candles
GROUP BY symbol, timeframe;

# Count total candles
SELECT COUNT(*) FROM candles;

# Check a specific symbol
SELECT datetime(timestamp/1000, 'unixepoch'), open, high, low, close, volume
FROM candles
WHERE symbol = 'AAPL' AND timeframe = '1d'
ORDER BY timestamp DESC
LIMIT 10;
```

## yfinance Limitations

- **Intraday data** (15m, 30m, 1h): only available for the last ~60 days
- **Daily data**: available for the full history
- The system automatically handles this by fetching daily data for older ranges and 15-minute data for recent ranges

## Deleting Cached Data

```bash
# Delete the entire database (next run will re-download everything)
rm data/candles.db

# Delete only CSV exports (they'll be re-exported from the DB)
rm data/cache/*.csv
```
