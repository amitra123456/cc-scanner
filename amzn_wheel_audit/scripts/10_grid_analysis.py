"""Analyse the tenor/delta grid honestly: in-sample (2019-02..2022-12) selection, out-of-sample (2023..2026-12) test,
yearly walk-forward re-selection, rank stability, and comparison with buy & hold and a same-beta AMZN + T-bill mix."""
from pathlib import Path
import numpy as np
import pandas as pd
from engine import load_market
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
C = pd.read_parquet(R / "grid_curves.parquet")
info = pd.read_csv(R / "grid_info.csv").set_index("key")
mk = load_market()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0)
ar = mk.S.pct_change()
bh = mk.S.reindex(C.index)
IS = ("2019-02-08", "2022-12-30"); OOS = ("2022-12-30", "2026-12-01")


def cagr(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


def mdd(s):
    return (s / s.cummax() - 1).min()


rows = []
for k in C:
    s = C[k]
    st = stats(s, rf=rf, bench=ar)
    rows.append(dict(key=k, cagr=cagr(s), cagr_is=cagr(s.loc[IS[0]:IS[1]]), cagr_oos=cagr(s.loc[OOS[0]:OOS[1]]),
                     maxdd=mdd(s), maxdd_is=mdd(s.loc[IS[0]:IS[1]]), maxdd_oos=mdd(s.loc[OOS[0]:OOS[1]]),
                     sharpe=st["sharpe"], beta=st["beta"], alpha=st["alpha_ann"], alpha_t=st["alpha_t"]))
T = pd.DataFrame(rows).set_index("key").join(info)
B = dict(cagr=cagr(bh), cagr_is=cagr(bh.loc[IS[0]:IS[1]]), cagr_oos=cagr(bh.loc[OOS[0]:OOS[1]]), maxdd=mdd(bh),
         maxdd_is=mdd(bh.loc[IS[0]:IS[1]]), maxdd_oos=mdd(bh.loc[OOS[0]:OOS[1]]))
for c in ["cagr", "cagr_is", "cagr_oos"]:
    T["x_" + c] = T[c] - B[c]
T.to_csv(R / "grid_summary.csv")
pct = lambda v: f"{v*100:5.1f}%"
print(f"configs: {len(T)}")
print(f"Buy & hold AMZN: full {pct(B['cagr'])}  in-sample {pct(B['cagr_is'])}  out-of-sample {pct(B['cagr_oos'])}  "
      f"maxDD {pct(B['maxdd'])} (IS {pct(B['maxdd_is'])}, OOS {pct(B['maxdd_oos'])})")
print(f"configs beating B&H CAGR: full {int((T.x_cagr>0).sum())}, in-sample {int((T.x_cagr_is>0).sum())}, "
      f"out-of-sample {int((T.x_cagr_oos>0).sum())}, both IS and OOS {int(((T.x_cagr_is>0)&(T.x_cagr_oos>0)).sum())}")
print("full-period CAGR across configs: min %s, median %s, 90th pct %s, max %s" %
      tuple(pct(v) for v in T.cagr.quantile([0, .5, .9, 1])))
sp_rank = T[["cagr_is", "cagr_oos"]].rank().corr().iloc[0, 1]
print(f"rank correlation of in-sample vs out-of-sample CAGR across configs: {sp_rank:.2f}")

cols = ["weeks", "delta", "blackout", "r1_pause", "cagr_is", "cagr_oos", "cagr", "maxdd", "sharpe", "beta", "alpha_t",
        "n_calls", "called", "synthetic_share"]
def show(df, n=10):
    d = df[cols].head(n).copy()
    for c in ["cagr_is", "cagr_oos", "cagr", "maxdd"]:
        d[c] = (d[c] * 100).round(1)
    for c in ["sharpe", "beta", "alpha_t", "synthetic_share"]:
        d[c] = d[c].round(2)
    print(d.to_string(index=False))

T["oos_rank"] = T.cagr_oos.rank(ascending=False).astype(int)
print("\n=== top 10 by IN-SAMPLE CAGR (2019-02..2022-12), with what they did OUT-OF-SAMPLE (2023..2026-12) ===")
top = T.sort_values("cagr_is", ascending=False)
show(top); print("their out-of-sample ranks (of %d):" % len(T), top.oos_rank.head(10).tolist())
print("\n=== top 10 by FULL-period CAGR (in-sample for everything: best-of-%d, inflated) ===" % len(T))
show(T.sort_values("cagr", ascending=False))

print("\n=== full-period CAGR %, by weeks x delta (blackout and pause as the spec: 14-day blackout, R1 pause on) ===")
sub = T[(T.blackout == "spec14") & (T.r1_pause)]
print((sub.pivot_table(index="delta", columns="weeks", values="cagr") * 100).round(1).to_string())
print("\n=== full-period CAGR %, by weeks x delta (simplest: no blackout, no pause) ===")
sub = T[(T.blackout == "none") & (~T.r1_pause)]
print((sub.pivot_table(index="delta", columns="weeks", values="cagr") * 100).round(1).to_string())
print("\n=== full-period CAGR %, by weeks x delta (no call spans earnings, no pause) ===")
sub = T[(T.blackout == "life") & (~T.r1_pause)]
print((sub.pivot_table(index="delta", columns="weeks", values="cagr") * 100).round(1).to_string())
print("\n=== averages by single dimension (full-period CAGR %, max DD %) ===")
for dim in ["weeks", "delta", "blackout", "r1_pause"]:
    print(T.groupby(dim)[["cagr", "maxdd", "beta"]].mean().mul([100, 100, 1]).round(2).to_string(), "\n")

# walk-forward: each January pick the config with the best CAGR from 2019-02-08 to the prior year end
ret = C.pct_change()
years = range(2020, 2027)
wf = []; picks = []
for y in years:
    hist = C.loc[:f"{y-1}-12-31"]
    score = (hist.iloc[-1] / hist.iloc[0])
    k = score.idxmax(); picks.append((y, k))
    wf.append(ret.loc[f"{y}-01-01":f"{y}-12-31", k])
wf = pd.concat(wf)
wf_eq = (1 + wf.fillna(0)).cumprod()
bh_wf = bh.loc[wf_eq.index[0]:] / bh.loc[:wf_eq.index[0]].iloc[-2]
print("=== walk-forward: each January switch to the config with the best CAGR so far ===")
for y, k in picks:
    print(f"  {y}: {k}")
s_wf = stats(wf_eq, rf=rf, bench=ar)
print(f"walk-forward 2020-01..2026-12: CAGR {pct(cagr(wf_eq))}, maxDD {pct(mdd(wf_eq))}, beta {s_wf['beta']:.2f}, "
      f"alpha t {s_wf['alpha_t']:.2f}  |  buy & hold same span: CAGR {pct(cagr(bh_wf))}, maxDD {pct(mdd(bh_wf))}")
mix = (1 + (s_wf["beta"] * ar + (1 - s_wf["beta"]) * rf).loc[wf_eq.index[0]:].fillna(0)).cumprod()
print(f"same-beta AMZN + T-bill mix: CAGR {pct(cagr(mix))}, maxDD {pct(mdd(mix))}")
pd.DataFrame(picks, columns=["year", "config"]).to_csv(R / "grid_walkforward_picks.csv", index=False)
