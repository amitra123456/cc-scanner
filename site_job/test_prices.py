"""Tests for the Yahoo after-hours repair, on made-up bars (no network). Run: python site_job/test_prices.py"""
import datetime as dt
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prices import regular_close, repair_close  # noqa: E402


class Tk:
    def __init__(self, meta):
        self.history_metadata = meta


def epoch(y, m, d, h=21):
    return int(dt.datetime(y, m, d, h, 0, tzinfo=dt.timezone.utc).timestamp())


idx = pd.DatetimeIndex(["2026-12-01", "2026-12-02", "2026-12-03"], tz="America/New_York")
gap = pd.Series([475.46, 476.54, math.nan], index=idx)
full = pd.Series([475.46, 476.54, 467.11], index=idx)
NY = "America/New_York"

# 1. Empty last bar, and Yahoo's regular close is for that same day: the bar is filled
out = repair_close(gap, Tk({"regularMarketPrice": 467.11, "regularMarketTime": epoch(2026, 12, 3), "exchangeTimezoneName": NY}))
assert list(out) == [475.46, 476.54, 467.11], list(out)
assert math.isnan(gap.iloc[-1]), "the input series must not be changed"

# 2. The regular close belongs to an earlier day: the empty bar is dropped, never filled with an old price
out = repair_close(gap, Tk({"regularMarketPrice": 476.54, "regularMarketTime": epoch(2026, 12, 2), "exchangeTimezoneName": NY}))
assert list(out) == [475.46, 476.54] and out.index[-1].date() == dt.date(2026, 12, 2)

# 3. No metadata, or a useless price: dropped
for meta in ({}, None, {"regularMarketPrice": None, "regularMarketTime": epoch(2026, 12, 3)},
             {"regularMarketPrice": 0.0, "regularMarketTime": epoch(2026, 12, 3)},
             {"regularMarketPrice": math.nan, "regularMarketTime": epoch(2026, 12, 3)}):
    assert len(repair_close(gap, Tk(meta))) == 2, meta

# 4. A complete series is returned as it is, whatever the metadata says
out = repair_close(full, Tk({"regularMarketPrice": 999.0, "regularMarketTime": epoch(2026, 12, 3), "exchangeTimezoneName": NY}))
assert list(out) == list(full)

# 5. The time may arrive as a pandas Timestamp; a late-evening UTC time is still the same New York day
d, px = regular_close(Tk({"regularMarketPrice": 467.11, "regularMarketTime": pd.Timestamp("2026-12-04 01:00", tz="UTC"),
                          "exchangeTimezoneName": NY}))
assert (d, px) == (dt.date(2026, 12, 3), 467.11), (d, px)

# 6. An empty series stays empty
assert len(repair_close(pd.Series([], dtype=float, index=pd.DatetimeIndex([], tz=NY)), Tk({}))) == 0
print("all price-repair tests passed")
