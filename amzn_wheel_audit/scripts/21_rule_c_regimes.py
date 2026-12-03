"""Single run of the regime versions of rule C fixed in the PREREGISTRATION.md addendum (AMZN only).
C-R1: rule C plus the spec's R1 pause. C-T: the spec's regime deltas divided by 3 (R1 = no call).
Pass marks: beat buy & hold AND beat rule C, in both 2011-10..2016-11 and 2016-12..2026-11."""
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings, regime_table
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(long=True); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
PER = [("2011-16 (second look)", "2011-10-03", "2016-12-01"), ("2016-26", "2016-12-02", "2026-12-01")]
C = dict(mode="real", lag=1, gap_delta=0.5, put_calib=True, vx_tenor_table=True, vx_until="2019-02-08", call_dte=14,
         call_dte_tol=3, use_r1_pause=False, use_blackout=False, put_delta=-0.50, rocket_guard=False, all_in=True,
         fixed_delta=0.10)
lab, dl = regime_table(mk, gap_delta=0.5)        # spec table; the engine lags it by one day
scaled = pd.DataFrame({"lab": lab, "delta": dl / 3.0})
V = [("Rule C (fixed 0.10, no regimes)", {}),
     ("C-R1: rule C + R1 pause", dict(use_r1_pause=True)),
     ("C-T: spec table / 3", dict(fixed_delta=None, use_r1_pause=True, signal_override=scaled))]


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


rows = []
for name, over in V:
    for plab, a, b in PER:
        eq, tr = run(Cfg(**{**C, **over, "start": a, "end": b}), mk=mk, chains=CH, earnings=E)
        s = stats(eq.equity, rf=rf, bench=ar)
        c = tr[tr.cp == "C"]
        rows.append(dict(rule=name, period=plab, cagr=s["cagr"], bh=cg(mk.S.loc[a:b]), maxdd=s["maxdd"], beta=s["beta"],
                         alpha_t=s["alpha_t"], calls=len(c), called=int((c.result == "called").sum()),
                         days_with_call=float(eq.call_open.mean()), avg_delta=float(c.target.mean()) if "target" in c else np.nan))
d = pd.DataFrame(rows)
base = d[d.rule.str.startswith("Rule C")].set_index("period").cagr
d["vs_bh"] = d.cagr - d.bh; d["vs_rule_c"] = d.cagr - d.period.map(base)
d.to_csv(R / "rule_c_regimes.csv", index=False)
t = d.copy()
for c in ["cagr", "bh", "vs_bh", "vs_rule_c", "maxdd", "days_with_call"]:
    t[c] = (t[c] * 100).round(1)
t[["beta", "alpha_t", "avg_delta"]] = t[["beta", "alpha_t", "avg_delta"]].round(3)
pd.set_option("display.width", 250)
print(t.to_string(index=False))
for name in [v[0] for v in V[1:]]:
    x = d[d.rule == name]
    print(f"{name}: beats B&H in both = {bool((x.vs_bh > 0).all())}; beats rule C in both = {bool((x.vs_rule_c > 0).all())}")
