"""Rerun the headline after correcting the modelled 1-week puts with the Alpaca trade check
(time value x1.30 from all 13 checked puts; x1.18 using only the 11 that did not span earnings)."""
import pickle
from pathlib import Path
import pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
H = dict(mode="real", lag=1, gap_delta=0.5, start="2016-12-02", end="2026-12-01", vx_until="2019-02-08")
rows = []


def add(name, eq, **kw):
    s = stats(eq, rf=rf, bench=ar)
    rows.append(dict(name=name, cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"], beta=s.get("beta"),
                     alpha=s.get("alpha_ann"), alpha_t=s.get("alpha_t"), final=eq.iloc[-1] / eq.iloc[0] * 37017, **kw))
    return s


for win, a in [("10y", "2016-12-02"), ("real quotes only", "2019-02-08")]:
    add("Buy & hold AMZN", mk.S.loc[a:H["end"]], window=win)
    for name, over in [("Before correction (puts x1.00)", {}),
                       ("Puts corrected x1.30 (all 13 checks) - NEW HEADLINE", dict(put_extr_mult=1.30)),
                       ("Puts corrected x1.18 (11 non-earnings checks)", dict(put_extr_mult=1.18)),
                       ("Puts x1.30, fills at mid", dict(put_extr_mult=1.30, fill_f=0.5))]:
        eq, tr = run(Cfg(**{**H, "start": a, **over}), mk=mk, chains=CH, earnings=E)
        s = add(name, eq.equity, window=win)
        if "NEW HEADLINE" in name:
            b = s["beta"]
            add(f"AMZN {b*100:.0f}% + T-bills (same beta)",
                (1 + (b * ar + (1 - b) * rf).loc[a:H["end"]].fillna(0)).cumprod(), window=win)
            if win == "10y":
                pickle.dump((eq, tr), open(R / "headline_10y_putfix.pkl", "wb"))
t = pd.DataFrame(rows); t.to_csv(R / "table_putfix.csv", index=False)
d = t.copy()
for c in ["cagr", "maxdd", "alpha"]:
    d[c] = (d[c] * 100).round(1)
for c in ["sharpe", "beta", "alpha_t"]:
    d[c] = d[c].astype(float).round(2)
d["final"] = d.final.round(0)
print(d.to_string(index=False))

sr = []
for day in mk.loc["2016-12-02":].index[:10]:
    eq, _ = run(Cfg(**{**H, "start": str(day.date()), "put_extr_mult": 1.30}), mk=mk, chains=CH, earnings=E)
    s = stats(eq.equity, rf=rf, bench=ar); sr.append((s["cagr"], s["maxdd"], s["alpha_t"]))
sr = pd.DataFrame(sr, columns=["cagr", "maxdd", "alpha_t"])
print("10 start days, corrected puts: CAGR %.1f%%-%.1f%%, DD %.1f%% to %.1f%%, alpha t %.2f to %.2f" %
      (sr.cagr.min() * 100, sr.cagr.max() * 100, sr.maxdd.min() * 100, sr.maxdd.max() * 100, sr.alpha_t.min(), sr.alpha_t.max()))
