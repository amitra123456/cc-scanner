"""Stress tests for rule C (always sell 2-week 0.10-delta calls; at-the-money put loop after call-aways, all cash in
shares). Run after the pre-registered test; these cannot change its verdict."""
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(long=True); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
PER = [("untouched 2011-16", "2011-10-03", "2016-12-01"), ("seen 2016-26", "2016-12-02", "2026-12-01")]
C = dict(mode="real", lag=1, gap_delta=0.5, put_calib=True, vx_tenor_table=True, vx_until="2019-02-08", call_dte=14,
         call_dte_tol=3, use_r1_pause=False, use_blackout=False, put_delta=-0.50, rocket_guard=False, all_in=True,
         fixed_delta=0.10)
V = [("Rule C as registered", {}),
     ("Fill at the bid (2x cost)", dict(fill_f=0.0)),
     ("Fill 25% of spread below the bid (3x cost)", dict(fill_f=-0.25)),
     ("Spreads doubled on VXAZN-priced days", dict(vx_spread_mult=2.0)),
     ("Spreads doubled + fill at the bid", dict(vx_spread_mult=2.0, fill_f=0.0)),
     ("Put calibration off", dict(put_calib=False)),
     ("Cash phase: spec 70-delta put + Rocket Guard", dict(put_delta=-0.70, rocket_guard=True, all_in=False)),
     ("Cash phase: buy straight back", dict(phase2="rebuy")),
     ("0.05 delta", dict(fixed_delta=0.05)),
     ("0.15 delta", dict(fixed_delta=0.15)),
     ("With 14-day earnings blackout", dict(use_blackout=True, blackout_days=14)),
     ("Same-close execution", dict(lag=0))]


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


rows = []; curves = {}
for name, over in V:
    for plab, a, b in PER:
        eq, tr = run(Cfg(**{**C, **over, "start": a, "end": b}), mk=mk, chains=CH, earnings=E)
        s = stats(eq.equity, rf=rf, bench=ar)
        rows.append(dict(variant=name, period=plab, cagr=s["cagr"], vs_bh=s["cagr"] - cg(mk.S.loc[a:b]), maxdd=s["maxdd"],
                         beta=s["beta"], alpha_t=s["alpha_t"]))
        if name == "Rule C as registered":
            curves[plab] = eq
d = pd.DataFrame(rows); d.to_csv(R / "rule_c_stress.csv", index=False)
t = d.copy()
for c in ["cagr", "vs_bh", "maxdd"]:
    t[c] = (t[c] * 100).round(1)
t[["beta", "alpha_t"]] = t[["beta", "alpha_t"]].round(2)
print(t.pivot_table(index="variant", columns="period", values=["cagr", "vs_bh", "maxdd"], sort=False).to_string())
# year by year, and where the edge comes from
eq = pd.concat([curves["untouched 2011-16"].equity, curves["seen 2016-26"].equity / curves["seen 2016-26"].equity.iloc[0]
                * curves["untouched 2011-16"].equity.iloc[-1]])
eq = eq[~eq.index.duplicated()]
yr = pd.DataFrame({"C": eq.resample("YE").last(), "BH": mk.S.reindex(eq.index).resample("YE").last()})
first = pd.DataFrame({"C": [eq.iloc[0]], "BH": [mk.S.reindex(eq.index).iloc[0]]})
yrr = pd.concat([first, yr]).pct_change().iloc[1:]; yrr.index = yr.index.year
yrr["diff"] = yrr.C - yrr.BH
print("\nyear by year % (2011 from Oct):"); print((yrr * 100).round(1).to_string())
print("years C beat buy & hold: %d of %d" % ((yrr["diff"] > 0).sum(), len(yrr)))
for plab, a, b in PER:
    tr = run(Cfg(**{**C, "start": a, "end": b}), mk=mk, chains=CH, earnings=E)[1]
    c = tr[tr.cp == "C"].copy(); p = tr[tr.cp == "P"].copy()
    c["payoff"] = np.maximum(c.S_exp - c.K, 0) * c.n * 100
    print(f"{plab}: calls {len(c)}, called away {int((c.result=='called').sum())}, call premium ${c.credit.sum():,.0f}, "
          f"paid out at expiry ${c.payoff.sum():,.0f}, puts {len(p)} (assigned {int((p.result=='assigned').sum())})")
