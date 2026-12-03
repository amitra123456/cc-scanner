"""Daily market data: AMZN, ^VIX, ^IRX (13-week T-bill), SPY, QQQ from Yahoo; AMZN second source from Nasdaq;
AMZN earnings dates from Yahoo, cross-checked against EDGAR 8-K filings with item 2.02 (results of operations).
Drops today's bar unless the US session has closed (Yahoo serves a partial bar during market hours)."""
import json, time
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import pandas as pd, requests, yfinance as yf

P = Path(__file__).resolve().parent.parent
D = P / "data"; D.mkdir(exist_ok=True)
now_et = datetime.now(ZoneInfo("America/New_York"))
today = pd.Timestamp(now_et.date())
session_closed = now_et.hour >= 17
print("now ET", now_et, "session closed:", session_closed)

out = {}
for s in ["AMZN", "^VIX", "^IRX", "SPY", "QQQ", "AAPL", "MSFT", "GOOGL", "META", "NVDA"]:
    for a in range(4):
        try:
            h = yf.Ticker(s).history(start="2014-01-01", auto_adjust=False, actions=True)
            if h.empty:
                raise ValueError("empty")
            break
        except Exception as e:
            print(s, "retry", e); time.sleep(3)
    h.index = h.index.tz_localize(None).normalize()
    if not session_closed:
        h = h[h.index < today]
    spl = h["Stock Splits"].replace(0, 1.0)
    fac = spl[::-1].cumprod()[::-1].shift(-1).fillna(1.0)   # product of splits strictly after each date
    df = pd.DataFrame({"open": h["Open"], "high": h["High"], "low": h["Low"], "close": h["Close"],
                       "adj_close": h["Adj Close"], "close_traded": h["Close"] * fac,
                       "split_factor_after": fac, "dividend": h["Dividends"], "split": h["Stock Splits"],
                       "volume": h["Volume"]})
    df.index.name = "date"
    fn = s.replace("^", "_")
    df.to_csv(D / f"{fn}.csv")
    out[fn] = (str(df.index[0].date()), str(df.index[-1].date()), len(df),
               {str(k.date()): float(v) for k, v in h["Stock Splits"][h["Stock Splits"] > 0].items()})
    print(fn, out[fn], flush=True)

# Second source: Nasdaq historical API (split-adjusted closes)
try:
    url = "https://api.nasdaq.com/api/quote/AMZN/historical?assetclass=stocks&fromdate=2016-01-01&limit=9999&todate=" + str(today.date())
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}, timeout=60)
    rows = r.json()["data"]["tradesTable"]["rows"]
    nq = pd.DataFrame(rows)
    nq["date"] = pd.to_datetime(nq["date"])
    nq["close"] = nq["close"].str.replace("$", "").str.replace(",", "").astype(float)
    nq[["date", "close"]].sort_values("date").to_csv(D / "AMZN_nasdaq.csv", index=False)
    print("nasdaq rows", len(nq))
except Exception as e:
    print("nasdaq failed", e)

# Earnings: Yahoo (limit 100 quarters) and EDGAR 8-K item 2.02
ed = yf.Ticker("AMZN").get_earnings_dates(limit=100)
yahoo = sorted({str(pd.Timestamp(d).tz_localize(None).date()) for d in ed.index})
edgar = []
try:
    hdr = {"User-Agent": "research-backtest admin@example.org"}
    sub = requests.get("https://data.sec.gov/submissions/CIK0001018724.json", headers=hdr, timeout=60).json()
    def take(block):
        for f, d, it in zip(block["form"], block["filingDate"], block.get("items", [""] * len(block["form"]))):
            if f == "8-K" and "2.02" in (it or ""):
                edgar.append(d)
    take(sub["filings"]["recent"])
    for extra in sub["filings"].get("files", []):
        blk = requests.get("https://data.sec.gov/submissions/" + extra["name"], headers=hdr, timeout=60).json()
        take(blk)
    edgar = sorted(set(edgar))
except Exception as e:
    print("edgar failed", e)
json.dump({"yahoo": yahoo, "edgar_8k_202": edgar}, open(D / "earnings.json", "w"), indent=1)
print("yahoo earnings", len(yahoo), yahoo[-6:])
print("edgar 8-K 2.02", len(edgar), edgar[-6:])
