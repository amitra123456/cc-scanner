"""Run the base strategy, the variants and the random-pick placebo fixed in BACKTEST_RULES.md, once each.
Saves results/bt_<name>_equity.csv, _calls.csv, _closed.csv and results/bt_summary.csv."""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
from cc_engine import Cfg, Data, run

P = Path(__file__).resolve().parent.parent; R = P / "results"
which = sys.argv[1:] or ["base", "variants", "costs", "placebo"]
t0 = time.time()
data = Data()
print("data loaded", round(time.time() - t0), "s; symbols with prices", len(data.px), flush=True)
RUNS = []
if "base" in which:
    RUNS += [("base", Cfg())]
if "variants" in which:
    RUNS += [("V2_neutral_strike", Cfg(strike_mode="neutral")), ("V3_trend_factor_strike", Cfg(strike_mode="trend")),
             ("V4_author_readings", Cfg(strike_mode="author")), ("V5_rsi14_only", Cfg(oversold="rsi14")),
             ("V6_no_oversold", Cfg(oversold="none")), ("V7_sharp_drop", Cfg(oversold="sharp_drop")),
             ("V8_one_month", Cfg(dte_mode="month"))]
if "costs" in which:
    RUNS += [("base_fill_at_bid", Cfg(fill_f=0.0))]
if "placebo" in which:
    RUNS += [(f"placebo_{k:02d}", Cfg(random_pick=True, seed=k)) for k in range(20)]
for name, cfg in RUNS:
    t1 = time.time()
    eq, calls, closed = run(cfg, data)
    eq.to_csv(R / f"bt_{name}_equity.csv")
    if not name.startswith("placebo"):
        calls.to_csv(R / f"bt_{name}_calls.csv", index=False); closed.to_csv(R / f"bt_{name}_closed.csv", index=False)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.equity.iloc[-1] / eq.equity.iloc[0]) ** (1 / yrs) - 1
    dd = (eq.equity / eq.equity.cummax() - 1).min()
    print(f"{name:28s} CAGR {cagr*100:6.2f}%  maxDD {dd*100:6.1f}%  calls {len(calls)}  positions closed {len(closed)}  "
          f"avg positions {eq.n_pos.mean():.1f}  [{time.time()-t1:.0f}s]", flush=True)
print("total", round(time.time() - t0), "s")
