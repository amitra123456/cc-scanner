"""Main comparison: spec model pricing vs real quotes, on the window covered by real AMZN chains.
Writes results/main_table.csv and results/main_equity.parquet and prints a markdown table."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent
R = P / "results"; R.mkdir(exist_ok=True)
mk = load_market(); E = load_earnings(); CH = load_chains()
cd = sorted(CH)
START = str(cd[0].date()); END = str(min(cd[-1], mk.index[-1]).date())
if len(sys.argv) > 1:
    START = sys.argv[1]
print("real-chain window", START, "to", END, "chain days", sum(1 for d in cd if START <= str(d.date()) <= END))

rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0)
amzn_r = mk.S.pct_change()
win = mk.loc[START:END]


def add(name, eq, tr=None, note=""):
    s = stats(eq, rf=rf, bench=amzn_r)
    row = dict(name=name, note=note, **s)
    if tr is not None and len(tr):
        c = tr[tr.cp == "C"]; p = tr[tr.cp == "P"]
        row.update(n_calls=len(c), n_puts=len(p), called=int((c.result == "called").sum()),
                   assigned=int((p.result == "assigned").sum()) if len(p) else 0,
                   rocket=int((p.result == "expired").sum()) if len(p) else 0)
    rows.append(row); curves[name] = eq / eq.iloc[0]
    return s


rows = []; curves = {}
bh = win.S * 1.0
add("Buy & hold AMZN", bh)
tb = (1 + rf.loc[START:END]).cumprod()
add("T-bills", tb)

configs = [
    ("Spec model, same-close (as published)", Cfg(mode="bs", lag=0, gap_delta=0.5, start=START, end=END)),
    ("Spec model, next-day", Cfg(mode="bs", lag=1, gap_delta=0.5, start=START, end=END)),
    ("Spec model, next-day, chain days only", Cfg(mode="bs", lag=1, gap_delta=0.5, bs_chain_days_only=True,
                                                  start=START, end=END)),
    ("REAL quotes, next-day (headline)", Cfg(mode="real", lag=1, gap_delta=0.5, start=START, end=END)),
    ("Real quotes, same-close", Cfg(mode="real", lag=0, gap_delta=0.5, start=START, end=END)),
    ("Real quotes, fill at mid", Cfg(mode="real", lag=1, fill_f=0.5, gap_delta=0.5, start=START, end=END)),
    ("Real quotes, fill at bid", Cfg(mode="real", lag=1, fill_f=0.0, gap_delta=0.5, start=START, end=END)),
    ("Real quotes, gap days sell 30-delta", Cfg(mode="real", lag=1, gap_delta=0.3, start=START, end=END)),
    ("Real quotes, 2-week real puts", Cfg(mode="real", lag=1, gap_delta=0.5, put_tenor="chain", start=START, end=END)),
]
eqs = {}
for name, cfg in configs:
    eq, tr = run(cfg, mk=mk, chains=CH, earnings=E)
    eqs[name] = (eq, tr)
    s = add(name, eq.equity, tr)
    print(f"{name:45s} CAGR {s['cagr']*100:6.2f}%  DD {s['maxdd']*100:6.1f}%  Sharpe {s['sharpe']:.2f}  "
          f"beta {s['beta']:.2f}  alpha {s['alpha_ann']*100:5.1f}% t {s['alpha_t']:.1f}", flush=True)
    tr.to_csv(R / f"trades_{name.split(',')[0].replace(' ','_')}_{abs(hash(name))%10000}.csv", index=False)

# same-beta AMZN + T-bill mix for the headline
hb = rows[[r["name"] for r in rows].index("REAL quotes, next-day (headline)")]["beta"]
mix_r = hb * amzn_r.loc[START:END] + (1 - hb) * rf.loc[START:END]
add(f"AMZN + T-bills at beta {hb:.2f}", (1 + mix_r.fillna(0)).cumprod())

tab = pd.DataFrame(rows)
tab.to_csv(R / "main_table.csv", index=False)
pd.DataFrame(curves).to_parquet(R / "main_equity.parquet")
with open(R / "main_eqs.pkl", "wb") as fh:
    import pickle; pickle.dump(eqs, fh)
cols = ["name", "cagr", "maxdd", "sharpe", "beta", "alpha_ann", "alpha_t", "worst_month", "max_uw_days"]
t = tab[cols].copy()
for c in ["cagr", "maxdd", "alpha_ann", "worst_month"]:
    t[c] = (t[c] * 100).round(1)
for c in ["sharpe", "beta", "alpha_t"]:
    t[c] = t[c].round(2)
print(t.to_string(index=False))
