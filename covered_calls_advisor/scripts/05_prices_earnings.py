"""Point-in-time S&P 500 membership (fja05680/sp500 history), and for every ticker that was a member at any time since
2018-06: Yahoo daily prices (split-adjusted close, as-traded close via split factors), dividends, splits, and earnings
dates. Writes data/universe/membership.parquet, data/prices/<TICKER>.parquet, data/earnings.json and a coverage log."""
import json, sys, time
from pathlib import Path
import pandas as pd, yfinance as yf

P = Path(__file__).resolve().parent.parent
U = P / "data" / "universe"; PX = P / "data" / "prices"; PX.mkdir(parents=True, exist_ok=True)
c = pd.read_csv(U / "sp500_components_updated.csv"); c["date"] = pd.to_datetime(c.date)
c = c[c.date >= "2018-06-01"].sort_values("date")
rows = [(d, t) for d, ts in zip(c.date, c.tickers) for t in ts.split(",")]
mem = pd.DataFrame(rows, columns=["date", "ticker"])
mem.to_parquet(U / "membership.parquet", index=False)
tickers = sorted(mem.ticker.unique())
print("tickers", len(tickers), flush=True)
ysym = lambda t: t.replace(".", "-")

ok, missing = [], []
for i, t in enumerate(tickers):
    f = PX / f"{t}.parquet"
    if f.exists():
        ok.append(t); continue
    h = None
    for a in range(3):
        try:
            h = yf.Ticker(ysym(t)).history(start="2017-01-01", end="2026-12-03", auto_adjust=False, actions=True)
            break
        except Exception as e:
            time.sleep(2)
    if h is None or h.empty or len(h) < 50:
        missing.append(t); continue
    h.index = h.index.tz_localize(None).normalize()
    spl = h["Stock Splits"].replace(0, 1.0)
    fac = spl[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    df = pd.DataFrame({"open": h.Open, "high": h.High, "low": h.Low, "close": h.Close, "split_factor_after": fac,
                       "dividend": h.Dividends, "split": h["Stock Splits"], "volume": h.Volume})
    df.to_parquet(f); ok.append(t)
    if i % 50 == 0:
        print(i, t, len(df), flush=True)
print("prices ok", len(ok), "missing", len(missing), flush=True)
json.dump({"ok": ok, "missing": missing}, open(U / "price_coverage.json", "w"), indent=1)

ef = P / "data" / "earnings.json"
earn = json.load(open(ef)) if ef.exists() else {}
for i, t in enumerate(ok):
    if t in earn:
        continue
    for a in range(3):
        try:
            ed = yf.Ticker(ysym(t)).get_earnings_dates(limit=40)
            earn[t] = sorted({str(pd.Timestamp(d).tz_localize(None).date()) for d in ed.index}) if ed is not None else []
            break
        except Exception as e:
            time.sleep(3)
    else:
        earn[t] = None
    if i % 25 == 0:
        json.dump(earn, open(ef, "w")); print("earnings", i, t, len(earn[t] or []), flush=True)
json.dump(earn, open(ef, "w"))
print("earnings ok", sum(1 for v in earn.values() if v), "empty/failed", [k for k, v in earn.items() if not v][:30])
