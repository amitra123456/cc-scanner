"""Untouched checks for the grid's best settings: (1) AMZN Dec 2016 - Feb 2019, priced from VXAZN with the tenor
table (no real quotes exist there; the grid never saw this period); (2) the same settings on AAPL, MSFT, GOOGL, META,
NVDA with real quotes 2019-02..2026-12 (the grid only used AMZN). Compared with buy & hold and a same-beta mix."""
import json
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
T = pd.read_csv(R / "grid_summary.csv")
picks = list(T.sort_values("cagr", ascending=False).key.head(5))        # best five in hindsight
picks += list(T.sort_values("cagr_is", ascending=False).key.head(1))    # best on the 2019-22 selection window
picks += ["w2|dspec|spec14|pause"]                                      # the original spec
picks = list(dict.fromkeys(picks))


def cfg_for(key, **kw):
    w, d, b, p = key.split("|")
    w = int(w[1:]); d = d[1:]; dte = 7 * w
    return Cfg(mode="real", lag=1, gap_delta=0.5, put_calib=True, call_dte=dte, call_dte_tol=3,
               use_r1_pause=(p == "pause"), use_blackout=(b != "none"), blackout_days=(14 if b == "spec14" else dte + 3),
               fixed_delta=(None if d == "spec" else float(d)), vx_tenor_table=True, **kw)


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


rows = []
mk = load_market(); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
a, b = "2016-12-02", "2019-02-07"
bh = cg(mk.S.loc[a:b])
for k in picks:
    eq, tr = run(cfg_for(k, start=a, end=b, vx_until="2019-02-08"), mk=mk, chains=CH, earnings=E)
    s = stats(eq.equity, rf=rf, bench=ar)
    mix = (1 + (s["beta"] * ar + (1 - s["beta"]) * rf).loc[a:b].fillna(0)).cumprod()
    rows.append(dict(test="AMZN 2016-12..2019-02 (VXAZN)", config=k, cagr=s["cagr"], bh=bh, mix=cg(mix),
                     maxdd=s["maxdd"], beta=s["beta"], alpha_t=s["alpha_t"]))
earn_all = json.load(open(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\earnings.json"))
for sym in ["AAPL", "MSFT", "GOOGL", "META", "NVDA"]:
    mks = load_market(sym); chs = load_chains(sym); Es = sorted(pd.Timestamp(x) for x in earn_all[sym])
    rfs = (mks.irx.shift(1) * mks.index.to_series().diff().dt.days / 365).fillna(0); rs = mks.S.pct_change()
    a2, b2 = "2019-02-08", "2026-12-01"
    bh2 = cg(mks.S.loc[a2:b2])
    for k in picks:
        eq, tr = run(cfg_for(k, start=a2, end=b2, sym=sym), mk=mks, chains=chs, earnings=Es)
        s = stats(eq.equity, rf=rfs, bench=rs)
        mix = (1 + (s["beta"] * rs + (1 - s["beta"]) * rfs).loc[a2:b2].fillna(0)).cumprod()
        rows.append(dict(test=f"{sym} 2019-02..2026-12 (real)", config=k, cagr=s["cagr"], bh=bh2, mix=cg(mix),
                         maxdd=s["maxdd"], beta=s["beta"], alpha_t=s["alpha_t"]))
    print(sym, "done", flush=True)
d = pd.DataFrame(rows); d["vs_bh"] = d.cagr - d.bh; d["vs_mix"] = d.cagr - d.mix
d.to_csv(R / "grid_holdouts.csv", index=False)
out = d.copy()
for c in ["cagr", "bh", "mix", "maxdd", "vs_bh", "vs_mix"]:
    out[c] = (out[c] * 100).round(1)
out[["beta", "alpha_t"]] = out[["beta", "alpha_t"]].round(2)
print(out.to_string(index=False))
print("\nmean gap vs buy & hold by config (all 6 holdout tests), % per year:")
print((d.groupby("config")[["vs_bh", "vs_mix"]].mean() * 100).round(1).sort_values("vs_bh", ascending=False).to_string())
print("\nholdout tests beaten (of 6) by config:")
print(d.assign(win=d.vs_bh > 0).groupby("config").win.sum().sort_values(ascending=False).to_string())
