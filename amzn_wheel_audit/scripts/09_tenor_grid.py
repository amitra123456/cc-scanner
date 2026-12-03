"""Grid over call tenor (2-7 weeks), strike delta, earnings rule and the R1 pause, on real quotes 2019-02-08..2026-12-01.
Everything else as the spec (2-week calls replaced; 1-week 70-delta puts + Rocket Guard after call-away; DRIP; next-day
decisions; fill = bid + 25% of spread; modelled puts corrected x1.30). Calls whose target expiry is not listed in the
data (mostly 3 and 5 weeks) are priced from the bracketing real expiries (scripts/08 validates this within ~1%).
Saves results/grid_curves.parquet (daily equity, one column per config) and results/grid_summary.csv."""
import itertools, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

P = Path(__file__).resolve().parent.parent
R = P / "results"
START, END = "2019-02-08", "2026-12-01"
WEEKS = [2, 3, 4, 5, 6, 7]
DELTAS = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40, "spec"]
BLACKOUT = ["spec14", "life", "none"]   # 14 days as spec / no call may span earnings / no blackout
PAUSE = [True, False]
G = {}


def init():
    from engine import load_market, load_chains, load_earnings
    G["mk"] = load_market(); G["ch"] = load_chains(); G["E"] = load_earnings()


def one(args):
    from engine import Cfg, run
    w, d, b, p = args
    dte = 7 * w
    cfg = Cfg(mode="real", lag=1, gap_delta=0.5, start=START, end=END, put_calib=True, call_dte=dte,
              call_dte_tol=3, use_r1_pause=p, use_blackout=(b != "none"),
              blackout_days=(14 if b == "spec14" else dte + 3),
              fixed_delta=(None if d == "spec" else d))
    eq, tr = run(cfg, mk=G["mk"], chains=G["ch"], earnings=G["E"])
    c = tr[tr.cp == "C"] if len(tr) else tr
    key = f"w{w}|d{d}|{b}|{'pause' if p else 'nopause'}"
    info = dict(key=key, weeks=w, delta=str(d), blackout=b, r1_pause=p, n_calls=len(c),
                called=int((c.result == "called").sum()) if len(c) else 0,
                synthetic_share=float(c.get("synthetic", pd.Series(dtype=float)).fillna(False).astype(bool).mean())
                if len(c) else 0.0)
    return key, eq.equity, info


if __name__ == "__main__":
    t0 = time.time()
    grid = list(itertools.product(WEEKS, DELTAS, BLACKOUT, PAUSE))
    curves = {}; infos = []
    with ProcessPoolExecutor(3, initializer=init) as ex:
        for i, (k, eq, info) in enumerate(ex.map(one, grid, chunksize=4)):
            curves[k] = eq; infos.append(info)
            if i % 20 == 0:
                print(f"{i+1}/{len(grid)} {k} [{time.time()-t0:.0f}s]", flush=True)
    C = pd.DataFrame(curves)
    C.to_parquet(R / "grid_curves.parquet")
    pd.DataFrame(infos).to_csv(R / "grid_info.csv", index=False)
    print("done", len(grid), "configs", round(time.time() - t0), "s")
