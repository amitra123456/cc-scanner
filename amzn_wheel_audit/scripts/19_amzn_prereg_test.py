"""Single run of the rules fixed in PREREGISTRATION.md (AMZN only).
Untouched period 2011-10-03..2016-12-01 (options priced from VXAZN); seen period 2016-12-02..2026-12-01
(VXAZN before 2019-02-08, real quotes after). Pass = beat buy & hold CAGR in both periods.
Robustness variants (delta, threshold) run afterwards and labelled; they do not change the verdict."""
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(long=True); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
PERIODS = [("untouched 2011-16", "2011-10-03", "2016-12-01"), ("seen 2016-26", "2016-12-02", "2026-12-01")]
expensive = lambda k: (mk.vx >= k * mk.rv21).shift(1).fillna(False).astype(bool)   # known at the previous close
BASE = dict(mode="real", lag=1, gap_delta=0.5, put_calib=True, vx_tenor_table=True, vx_until="2019-02-08",
            call_dte=14, call_dte_tol=3, use_r1_pause=False, use_blackout=False,
            put_delta=-0.50, rocket_guard=False, all_in=True)
RULES = [("A. Sell only when options are expensive (0.20 delta, 1.2x)", dict(fixed_delta=0.20, call_allow=expensive(1.2))),
         ("B. Sell only into earnings (0.20 delta)", dict(fixed_delta=0.20, earnings_only=True)),
         ("C. Thin overlay (0.10 delta, always)", dict(fixed_delta=0.10)),
         ("Ref: spec as written", dict(mode="real", use_r1_pause=True, use_blackout=True, fixed_delta=None,
                                       put_delta=-0.70, rocket_guard=True, all_in=False)),
         ("Ref: spec calls + your cash phase", dict(use_r1_pause=True, use_blackout=True, fixed_delta=None))]
ROBUST = [("A at 0.15 delta", dict(fixed_delta=0.15, call_allow=expensive(1.2))),
          ("A at 0.25 delta", dict(fixed_delta=0.25, call_allow=expensive(1.2))),
          ("A with threshold 1.1x", dict(fixed_delta=0.20, call_allow=expensive(1.1))),
          ("A with threshold 1.3x", dict(fixed_delta=0.20, call_allow=expensive(1.3))),
          ("B at 0.15 delta", dict(fixed_delta=0.15, earnings_only=True)),
          ("B at 0.25 delta", dict(fixed_delta=0.25, earnings_only=True))]


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


rows = []
for group, rules in [("pre-registered", RULES), ("robustness (after the run)", ROBUST)]:
    for name, over in rules:
        for plab, a, b in PERIODS:
            cfg = Cfg(**{**BASE, **over, "start": a, "end": b})
            eq, tr = run(cfg, mk=mk, chains=CH, earnings=E)
            s = stats(eq.equity, rf=rf, bench=ar)
            mix = (1 + (s["beta"] * ar + (1 - s["beta"]) * rf).loc[a:b].fillna(0)).cumprod()
            c = tr[tr.cp == "C"] if len(tr) else tr
            rows.append(dict(group=group, rule=name, period=plab, cagr=s["cagr"], bh=cg(mk.S.loc[a:b]), mix=cg(mix),
                             maxdd=s["maxdd"], bh_dd=(mk.S.loc[a:b] / mk.S.loc[a:b].cummax() - 1).min(),
                             beta=s["beta"], alpha_t=s["alpha_t"], calls=len(c),
                             called=int((c.result == "called").sum()) if len(c) else 0,
                             days_with_call=float(eq.call_open.mean())))
        print("done", name, flush=True)
d = pd.DataFrame(rows); d["vs_bh"] = d.cagr - d.bh; d["vs_mix"] = d.cagr - d.mix
d.to_csv(R / "amzn_prereg_test.csv", index=False)
t = d.copy()
for c in ["cagr", "bh", "mix", "maxdd", "bh_dd", "vs_bh", "vs_mix", "days_with_call"]:
    t[c] = (t[c] * 100).round(1)
t[["beta", "alpha_t"]] = t[["beta", "alpha_t"]].round(2)
pd.set_option("display.width", 250)
print(t[["group", "rule", "period", "cagr", "bh", "vs_bh", "mix", "vs_mix", "maxdd", "bh_dd", "beta", "alpha_t", "calls",
         "called", "days_with_call"]].to_string(index=False))
v = d[d.group == "pre-registered"].groupby("rule").vs_bh.apply(lambda s: bool((s > 0).all()))
print("\nPASS (beat buy & hold in both periods):"); print(v.to_string())
