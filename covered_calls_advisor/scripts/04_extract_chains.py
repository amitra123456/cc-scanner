"""Extract real end-of-day CALL quotes for every symbol in the DoltHub options dataset (2019-02..2026-12):
expiries up to 40 days out, deltas 0.25-0.97 (covers 2% out of the money to deep in the money for 1-6 week calls).
Month-by-month date-range queries against the local clone (the table's key starts with date).
Output: data/chains/calls_<YYYY>.parquet with date, sym, expiration, strike, bid, ask, iv, delta (as traded)."""
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

P = Path(__file__).resolve().parent.parent
DOLT = r"C:\Users\amitr\tools\dolt\dolt-windows-amd64\bin\dolt.exe"
DB = Path(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\dolt_options")
RAW = P / "data" / "chains_raw"; RAW.mkdir(parents=True, exist_ok=True)
OUT = P / "data" / "chains"; OUT.mkdir(parents=True, exist_ok=True)
months = pd.period_range("2019-02", "2026-12", freq="M")
t0 = time.time()


def fetch(m):
    f = RAW / f"{m}.csv"
    if f.exists() and f.stat().st_size > 0:
        return m, "cached"
    a, b = m.start_time.date(), m.end_time.date()
    q = (f"SELECT date, act_symbol AS sym, expiration, strike, bid, ask, vol AS iv, delta FROM option_chain "
         f"WHERE date BETWEEN '{a}' AND '{b}' AND call_put='Call' AND delta BETWEEN 0.25 AND 0.97 "
         f"AND expiration <= DATE_ADD(date, INTERVAL 40 DAY)")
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

for y in sorted({m.year for m in months}):
    parts = []
    for f in sorted(RAW.glob(f"{y}-*.csv")):
        ch = pd.read_csv(f, dtype={"sym": "category"})
        if ch.empty:
            continue
        for c in ("date", "expiration"):
            ch[c] = pd.to_datetime(ch[c])
        for c in ("strike", "bid", "ask", "iv", "delta"):
            ch[c] = pd.to_numeric(ch[c], errors="coerce").astype("float32")
        parts.append(ch)
    if parts:
        df = pd.concat(parts, ignore_index=True)
        df["sym"] = df.sym.astype(str)
        df.to_parquet(OUT / f"calls_{y}.parquet", index=False)
        print(y, len(df), "rows", df.sym.nunique(), "symbols", df.date.nunique(), "dates", flush=True)
print("done", round(time.time() - t0), "s")
