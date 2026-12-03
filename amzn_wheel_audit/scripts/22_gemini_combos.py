"""Gemini's Combo A and Combo B (see PREREGISTRATION.md addendum), tested three ways:
  1. Gemini's pricing model (Black-Scholes, IV = max(20%, 1.1 x RV21), 2% haircut, same-close), 2016-12..2026-12,
     10 start days -> check the claimed numbers.
  2. Real option data (DoltHub quotes from 2019-02, VXAZN before), 2016-12..2026-12, 10 start days.
  3. Real option data, 2011-10..2016-12 (years Gemini did not use).
Writes results/gemini_combos.csv."""
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings, regime_table
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(long=True); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
sma50 = mk.S.rolling(50).mean()
lab, _ = regime_table(mk, gap_delta=0.5)     # spec's labels and priority order: R1, R2, R3, R4A, R4B_deep, R4B_bear, GAP


def combo(kind, gap=0.30):
    d = pd.Series(np.nan, index=mk.index)
    d[lab == "R1"] = 0.0; d[lab == "R2"] = 0.30; d[lab == "R3"] = 0.25; d[lab == "R4A"] = 0.0; d[lab == "GAP"] = gap
    if kind == "A":
        d[lab == "R4B_deep"] = 0.20
        d[lab == "R4B_bear"] = np.where(sma50[lab == "R4B_bear"] < mk.sma200[lab == "R4B_bear"], 0.50, 0.25)
    else:
        d[lab == "R4B_deep"] = 0.0; d[lab == "R4B_bear"] = 0.25
    d[mk.sma200.isna()] = np.nan
    return pd.DataFrame({"lab": lab, "delta": d})


SHARED = dict(gap_delta=0.5, use_r1_pause=True, use_blackout=True, blackout_days=14, blackout_wait=5, fixed_delta=None)
REAL = dict(mode="real", lag=1, put_calib=True, vx_tenor_table=True, vx_until="2019-02-08")
MODEL = dict(mode="bs", lag=0, cash_yield=False)
V = [("Combo A as written (70d put + Rocket Guard, T-bills)", dict(signal_override=combo("A"))),
     ("Combo A + spare sweep (70d put + Rocket Guard)", dict(signal_override=combo("A"), all_in=True)),
     ("Combo A + ATM put loop + spare sweep", dict(signal_override=combo("A"), all_in=True, put_delta=-0.50,
                                                    rocket_guard=False)),
     ("Combo B as written", dict(signal_override=combo("B"))),
     ("Combo A as written, gap days 20d", dict(signal_override=combo("A", 0.20))),
     ("Combo B as written, gap days 20d", dict(signal_override=combo("B", 0.20))),
     ("Ref: original spec", {}),
     ("Ref: rule C (0.10d always + ATM put loop)", dict(use_r1_pause=False, use_blackout=False, fixed_delta=0.10,
                                                         put_delta=-0.50, rocket_guard=False, all_in=True))]


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


starts = list(mk.loc["2016-12-02":].index[:10])
rows = []
for name, over in V:
    for pricing, base in [("Gemini model", MODEL), ("real data", REAL)]:
        if pricing == "Gemini model" and "rule C" in name:
            continue
        for k, st in enumerate(starts):
            cfg = Cfg(**{**SHARED, **base, **over, "start": str(st.date()), "end": "2026-12-01"})
            if "rule C" in name and "fixed_delta" in over:
                cfg.use_r1_pause = False
            eq, tr = run(cfg, mk=mk, chains=CH, earnings=E)
            s = stats(eq.equity, rf=rf, bench=ar)
            rows.append(dict(variant=name, pricing=pricing, period="2016-26", start=st.date(), cagr=s["cagr"],
                             maxdd=s["maxdd"], sharpe_raw=s["sharpe0"], sharpe=s["sharpe"], beta=s["beta"],
                             alpha_t=s["alpha_t"], bh=cg(mk.S.loc[st:"2026-12-01"])))
    eq, tr = run(Cfg(**{**SHARED, **REAL, **over, "start": "2011-10-03", "end": "2016-12-01"}), mk=mk, chains=CH,
                 earnings=E)
    s = stats(eq.equity, rf=rf, bench=ar)
    rows.append(dict(variant=name, pricing="real data", period="2011-16", start=pd.Timestamp("2011-10-03").date(),
                     cagr=s["cagr"], maxdd=s["maxdd"], sharpe_raw=s["sharpe0"], sharpe=s["sharpe"], beta=s["beta"],
                     alpha_t=s["alpha_t"], bh=cg(mk.S.loc["2011-10-03":"2016-12-01"])))
    print("done", name, flush=True)
d = pd.DataFrame(rows); d["vs_bh"] = d.cagr - d.bh
d.to_csv(R / "gemini_combos.csv", index=False)
pd.set_option("display.width", 250)
g = d[d.period == "2016-26"].groupby(["variant", "pricing"], sort=False)
summ = pd.DataFrame({"first_start_cagr": g.cagr.first(), "median_cagr": g.cagr.median(), "min_cagr": g.cagr.min(),
                     "max_cagr": g.cagr.max(), "median_maxdd": g.maxdd.median(), "median_sharpe_raw": g.sharpe_raw.median(),
                     "median_beta": g.beta.median(), "median_alpha_t": g.alpha_t.median(),
                     "starts_beating_bh": g.vs_bh.apply(lambda s: int((s > 0).sum()))})
for c in ["first_start_cagr", "median_cagr", "min_cagr", "max_cagr", "median_maxdd"]:
    summ[c] = (summ[c] * 100).round(2)
print("\n=== 2016-12 to 2026-12, 10 start days (buy & hold: %.2f%% from the first start, max DD -56.1%%, raw Sharpe 0.76) ==="
      % (cg(mk.S.loc["2016-12-02":"2026-12-01"]) * 100))
print(summ.round(2).to_string())
h = d[d.period == "2011-16"].set_index("variant")[["cagr", "bh", "vs_bh", "maxdd", "sharpe_raw", "beta", "alpha_t"]]
for c in ["cagr", "bh", "vs_bh", "maxdd"]:
    h[c] = (h[c] * 100).round(1)
print("\n=== 2011-10 to 2016-12, real data (VXAZN-priced; Gemini did not use these years) ===")
print(h.round(2).to_string())
