"""Round 2 analysis: each improvement and the combined versions against SPY, the same-beta SPY + T-bill mix (each run's
own beta), and the random-pick placebo for C1; both halves; the pre-registered pass mark. Writes results/bt_round2.csv."""
from pathlib import Path
import numpy as np, pandas as pd
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
AMZN_D = Path(r"C:\Users\amitr\Documents\Claude\amzn_wheel_audit\data")
spy = pd.read_csv(AMZN_D / "SPY.csv", parse_dates=["date"]).set_index("date").adj_close
irx = pd.read_csv(AMZN_D / "_IRX_long.csv", parse_dates=["date"]).set_index("date").close / 100
ld = lambda n: pd.read_csv(R / f"bt_{n}_equity.csv", parse_dates=["date"]).set_index("date").equity
base = ld("base"); idx = base.index
rf = (irx.reindex(idx).ffill().shift(1) * idx.to_series().diff().dt.days / 365).fillna(0)
spy_r = spy.reindex(idx).ffill().pct_change()
HALVES = [("full", None, None), ("2019-22", "2019-02-01", "2022-12-31"), ("2023-26", "2023-01-01", "2026-12-31")]
runs = ["base", "I1_20_positions", "I2_30_positions", "I3_no_oversold", "I4_one_month", "I5_top_quartile_iv",
        "I6_spx_200d_filter", "C1_combined_20", "C2_combined_30"]
rows = []


def evaluate(name, eq):
    out = []
    for lab, a, b in HALVES:
        e = eq if a is None else eq.loc[a:b]
        s = stats(e, rf=rf, bench=spy_r)
        mix = (1 + (s["beta"] * spy_r + (1 - s["beta"]) * rf).loc[e.index[0]:e.index[-1]].fillna(0)).cumprod()
        sm = stats(mix, rf=rf, bench=spy_r); sp = stats(spy.reindex(e.index).ffill(), rf=rf, bench=spy_r)
        out.append(dict(name=name, period=lab, cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"], beta=s["beta"],
                        alpha=s["alpha_ann"], alpha_t=s["alpha_t"], worst_month=s["worst_month"], spy_cagr=sp["cagr"],
                        mix_cagr=sm["cagr"], mix_maxdd=sm["maxdd"]))
    return out


for n in runs:
    if (R / f"bt_{n}_equity.csv").exists():
        rows += evaluate(n, ld(n))
pl = [ld(f"C1_placebo_{k:02d}") for k in range(10) if (R / f"bt_C1_placebo_{k:02d}_equity.csv").exists()]
if pl:
    pr = [evaluate("p", e) for e in pl]
    for j, (lab, _, _) in enumerate(HALVES):
        vals = [x[j] for x in pr]
        rows.append(dict(name=f"C1 placebo (random picks), median of {len(pl)}", period=lab,
                         **{k: float(np.median([v[k] for v in vals])) for k in vals[0] if k not in ("name", "period")}))
T = pd.DataFrame(rows); T["vs_spy"] = T.cagr - T.spy_cagr; T["vs_mix"] = T.cagr - T.mix_cagr
T.to_csv(R / "bt_round2.csv", index=False)
pd.set_option("display.width", 250)
for lab, _, _ in HALVES:
    t = T[T.period == lab].copy()
    for c in ["cagr", "maxdd", "alpha", "worst_month", "spy_cagr", "mix_cagr", "mix_maxdd", "vs_spy", "vs_mix"]:
        t[c] = (t[c] * 100).round(1)
    for c in ["sharpe", "beta", "alpha_t"]:
        t[c] = t[c].astype(float).round(2)
    print(f"\n=== {lab} ===")
    print(t.drop(columns="period").to_string(index=False))
if pl:
    pc = [evaluate("p", e)[0]["cagr"] for e in pl]
    c1 = T[(T.name == "C1_combined_20") & (T.period == "full")].cagr
    if len(c1):
        print(f"\nC1 placebo CAGRs: {sorted(round(x*100,1) for x in pc)}; C1 {c1.iloc[0]*100:.1f}% "
              f"(beats {sum(c1.iloc[0] > x for x in pc)} of {len(pc)})")
print("\nPASS MARK (pre-registered): beat SPY and same-beta mix over the full period, alpha t > 2, ahead of the mix in both halves")
for n in ["C1_combined_20", "C2_combined_30"]:
    t = T[T.name == n].set_index("period")
    if len(t) == 3:
        ok = (t.loc["full", "vs_spy"] > 0) and (t.loc["full", "vs_mix"] > 0) and (t.loc["full", "alpha_t"] > 2) and \
             (t.loc["2019-22", "vs_mix"] > 0) and (t.loc["2023-26", "vs_mix"] > 0)
        print(f"  {n}: {'PASS' if ok else 'FAIL'}  (vs SPY {t.loc['full','vs_spy']*100:+.1f}, vs mix {t.loc['full','vs_mix']*100:+.1f}, "
              f"alpha t {t.loc['full','alpha_t']:.2f}, halves vs mix {t.loc['2019-22','vs_mix']*100:+.1f} / {t.loc['2023-26','vs_mix']*100:+.1f})")
