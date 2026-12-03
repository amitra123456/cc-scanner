"""Extract real end-of-day option chains (calls and puts) from the local DoltHub clone.

Source: DoltHub post-no-preference/options, cloned at csp_nirvana_audit/data/dolt_options.
The table's primary key starts with date, so we query month by month (date-range scan).
Symbols: AMZN (the strategy) plus other mega-caps used only as an out-of-design robustness check.
Output: data/options/<SYM>.parquet with date, expiration, strike, cp, bid, ask, iv, delta.
'FB' rows (before the 2022-06-09 rename) are stored as META.
"""
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

P = Path(__file__).resolve().parent.parent
DOLT = r"C:\Users\amitr\tools\dolt\dolt-windows-amd64\bin\dolt.exe"
DB = Path(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\dolt_options")
RAW = P / "data" / "raw_months"; RAW.mkdir(parents=True, exist_ok=True)
OUT = P / "data" / "options"; OUT.mkdir(parents=True, exist_ok=True)
SYMS = ["AMZN", "AAPL", "MSFT", "GOOGL", "META", "FB", "NVDA"]
ALIAS = {"FB": "META"}
ins = ",".join(f"'{s}'" for s in SYMS)

if "--pull" in sys.argv:
    t = time.time()
    r = subprocess.run([DOLT, "pull"], cwd=DB, capture_output=True, text=True)
    print("pull rc", r.returncode, r.stdout[-300:], r.stderr[-300:], f"{time.time()-t:.0f}s", flush=True)

months = pd.period_range("2019-02", "2026-12", freq="M")
last_month = str(months[-1])
t0 = time.time()


def fetch(m):
    f = RAW / f"{m}.csv"
    # always refresh the last two months (data may have been pulled since)
    if f.exists() and f.stat().st_size > 0 and str(m) < str(months[-2]):
        return m, "cached"
    a, b = m.start_time.date(), m.end_time.date()
    q = (f"SELECT date, act_symbol, expiration, strike, call_put, bid, ask, vol AS iv, delta FROM option_chain "
         f"WHERE date BETWEEN '{a}' AND '{b}' AND act_symbol IN ({ins})")
    tmp = f.with_suffix(".tmp")
    with open(tmp, "w") as fh:
        r = subprocess.run([DOLT, "sql", "-r", "csv", "-q", q], cwd=DB, stdout=fh, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        return m, "ERROR " + r.stderr[:300]
    tmp.replace(f)
    return m, f"{f.stat().st_size/1e6:.1f} MB"


with ThreadPoolExecutor(3) as ex:
    for m, msg in ex.map(fetch, months):
        print(f"{m} {msg} ({time.time()-t0:.0f}s)", flush=True)

parts = {}
for f in sorted(RAW.glob("*.csv")):
    ch = pd.read_csv(f)
    if ch.empty:
        continue
    for c in ("date", "expiration"):
        ch[c] = pd.to_datetime(ch[c])
    for c in ("strike", "bid", "ask", "iv", "delta"):
        ch[c] = pd.to_numeric(ch[c], errors="coerce").astype("float64")
    ch["cp"] = ch.pop("call_put").str[0]
    sym = ch.pop("act_symbol").astype(str).replace(ALIAS)
    for s, g in ch.groupby(sym.values):
        parts.setdefault(s, []).append(g)
for s, lst in parts.items():
    df = (pd.concat(lst).drop_duplicates(["date", "expiration", "strike", "cp"])
          .sort_values(["date", "cp", "expiration", "strike"]))
    df.to_parquet(OUT / f"{s}.parquet", index=False)
    print(f"{s:6s} rows={len(df):8d} {df.date.min().date()}..{df.date.max().date()} dates={df.date.nunique()} "
          f"calls={int((df.cp=='C').sum())} puts={int((df.cp=='P').sum())}", flush=True)
print("done", round(time.time() - t0), "s")
