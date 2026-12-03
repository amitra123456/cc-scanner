"""Round 2 (improvements) as fixed in BACKTEST_RULES.md: I1-I6, combined C1/C2, and a 10-seed placebo for C1.
Usage: python 09_run_round2.py [names...] ; with 'placebo_lo' / 'placebo_hi' splitting the seeds over two workers."""
import sys, time
from pathlib import Path
from cc_engine import Cfg, Data, run

P = Path(__file__).resolve().parent.parent; R = P / "results"
C1 = dict(max_pos=20, capital=2e6, oversold="none", dte_mode="month", iv_quantile_min=0.75, spx_200_filter=True)
RUNS = {"I1_20_positions": Cfg(max_pos=20, capital=2e6), "I2_30_positions": Cfg(max_pos=30, capital=3e6),
        "I3_no_oversold": Cfg(oversold="none"), "I4_one_month": Cfg(dte_mode="month"),
        "I5_top_quartile_iv": Cfg(iv_quantile_min=0.75), "I6_spx_200d_filter": Cfg(spx_200_filter=True),
        "C1_combined_20": Cfg(**C1), "C2_combined_30": Cfg(**{**C1, "max_pos": 30, "capital": 3e6})}
PL = {f"C1_placebo_{k:02d}": Cfg(**{**C1, "iv_quantile_min": None, "random_pick": True, "seed": k}) for k in range(10)}
args = sys.argv[1:]
names = []
for a in args:
    if a == "main":
        names += list(RUNS)
    elif a == "placebo_lo":
        names += list(PL)[:5]
    elif a == "placebo_hi":
        names += list(PL)[5:]
    else:
        names.append(a)
data = Data(); allr = {**RUNS, **PL}
for n in names:
    if (R / f"bt_{n}_equity.csv").exists():
        continue
    t0 = time.time()
    eq, calls, closed = run(allr[n], data)
    eq.to_csv(R / f"bt_{n}_equity.csv")
    if "placebo" not in n:
        calls.to_csv(R / f"bt_{n}_calls.csv", index=False); closed.to_csv(R / f"bt_{n}_closed.csv", index=False)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.equity.iloc[-1] / eq.equity.iloc[0]) ** (1 / yrs) - 1
    dd = (eq.equity / eq.equity.cummax() - 1).min()
    print(f"{n:24s} CAGR {cagr*100:6.2f}%  maxDD {dd*100:6.1f}%  calls {len(calls)}  avg positions {eq.n_pos.mean():.1f} "
          f"[{time.time()-t0:.0f}s]", flush=True)
print("total done")
