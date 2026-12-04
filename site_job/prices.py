"""Closing prices from Yahoo, with its after-hours gap repaired.

From about 8 pm New York time until the next morning, Yahoo serves the latest daily bar with a volume but no
prices (NaN). The same response still carries that day's official regular-session close, in its metadata.
These helpers put that close into the empty bar. If Yahoo has no such price for that day, the empty bar is
dropped, so a series never ends in a made-up or carried-forward value.
"""
import datetime as dt
import math
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf


def regular_close(tk: yf.Ticker):
    """(date, price) of the last regular session Yahoo reports for this ticker, or (None, None)."""
    try:
        m = tk.history_metadata or {}
        px, t = m.get("regularMarketPrice"), m.get("regularMarketTime")
        if px is None or t is None:
            return None, None
        tz = ZoneInfo(m.get("exchangeTimezoneName") or "America/New_York")
        when = t.to_pydatetime() if hasattr(t, "to_pydatetime") else dt.datetime.fromtimestamp(float(t), dt.timezone.utc)
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        px = float(px)
        return (when.astimezone(tz).date(), px) if (math.isfinite(px) and px > 0) else (None, None)
    except Exception:  # noqa: BLE001
        return None, None


def repair_close(close: pd.Series, tk: yf.Ticker) -> pd.Series:
    """Daily closes without gaps. `tk` must be the ticker whose history() produced `close`."""
    close = close.astype(float).copy()
    if len(close) and math.isnan(close.iloc[-1]):
        d, px = regular_close(tk)
        if px is not None and d == close.index[-1].date():
            close.iloc[-1] = px
    return close.dropna()


def repair_frame(close: pd.DataFrame):
    """The same for a yf.download() frame of closes, one column per symbol: fills the last row.
    Returns (frame, symbols whose last close is still missing)."""
    close = close.copy()
    if not len(close):
        return close, list(close.columns)
    last, missing = close.index[-1], []
    for sym in close.columns:
        if pd.notna(close.loc[last, sym]):
            continue
        tk = yf.Ticker(sym)
        try:
            tk.history(period="5d")
            d, px = regular_close(tk)
        except Exception:  # noqa: BLE001
            d, px = None, None
        if px is not None and d == last.date():
            close.loc[last, sym] = px
        else:
            missing.append(sym)
    return close, missing
