"""Rule C (always sell 2-week calls; after a call-away, at-the-money 1-week put loop with all spare cash in shares)
at call deltas 0.05-0.30. AMZN 2011-10..2016-11 (VXAZN-priced) and 2016-12..2026-11 (real quotes from 2019-02),
2016-26 also over 10 start days. Writes results/rule_c_deltas.csv."""
from pathlib import Path
import numpy as np, pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(long=True); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
C = dict(mode="real", lag=1, gap_delta=0.5, put_calib=True, vx_tenor_table=True, vx_until="2019-02-08", call_dte=14,
         call_dte_tol=3, use_r1_pause=False, use_blackout=False, put_delta=-0.50, rocket_guard=False, all_in=True)


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


rows = []
starts = list(mk.loc["2016-12-02":].index[:10])
for dlt in [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]:
    for plab, a, b in [("2011-16", "2011-10-03", "2016-12-01")] + [(f"2016-26 s{k}", str(s.date()), "2026-12-01")
                                                                     for k, s in enumerate(starts)]:
        eq, tr = run(Cfg(**{**C, "fixed_delta": dlt, "start": a, "end": b}), mk=mk, chains=CH, earnings=E)
        st = stats(eq.equity, rf=rf, bench=ar)
        c = tr[tr.cp == "C"].copy(); p = tr[tr.cp == "P"]
        c["payoff"] = np.maximum(c.S_exp - c.K, 0) * c.n * 100
        yrs = (pd.Timestamp(b) - pd.Timestamp(a)).days / 365.25
        rows.append(dict(delta=dlt, period=plab, cagr=st["cagr"], bh=cg(mk.S.loc[a:b]), maxdd=st["maxdd"], beta=st["beta"],
                         alpha_t=st["alpha_t"], calls=len(c), called=int((c.result == "called").sum()),
                         called_per_yr=(c.result == "called").sum() / yrs, call_rate=(c.result == "called").mean(),
                         premium_over_payout=c.credit.sum() / max(c.payoff.sum(), 1e-9),
                         put_days=float(eq.put_open.mean())))
    print("done", dlt, flush=True)
d = pd.DataFrame(rows); d["vs_bh"] = d.cagr - d.bh
d.to_csv(R / "rule_c_deltas.csv", index=False)
a = d[d.period == "2011-16"].set_index("delta")
b = d[d.period.str.startswith("2016-26")].groupby("delta")
b0 = d[d.period == "2016-26 s0"].set_index("delta")
out = pd.DataFrame({
    "2011-16 CAGR": a.cagr * 100, "2011-16 vs B&H": a.vs_bh * 100, "2011-16 maxDD": a.maxdd * 100,
    "2016-26 CAGR (median 10 starts)": b.cagr.median() * 100, "2016-26 vs B&H (median)": b.vs_bh.median() * 100,
    "starts beating B&H": b.vs_bh.apply(lambda s: int((s > 0).sum())), "2016-26 maxDD": b0.maxdd * 100,
    "beta": b0.beta, "alpha t": b0.alpha_t, "calls called away (2016-26)": b0.called,
    "call-away rate": b0.call_rate * 100, "premium / payout": b0.premium_over_payout, "days in put phase %": b0.put_days * 100})
print("buy & hold: 2011-16 %.1f%%, 2016-26 %.1f%%" % (a.bh.iloc[0] * 100, b0.bh.iloc[0] * 100))
pd.set_option("display.width", 250)
print(out.round(2).to_string())
