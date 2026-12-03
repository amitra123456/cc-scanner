"""Untouched tests for the whole plain-calls block (no earnings rule, no R1 pause; 2-7 weeks x 7 deltas = 42 settings):
  AMZN 2016-12-02..2019-02-07, priced from VXAZN with the tenor table (the grid never saw this period);
  AAPL, MSFT, GOOGL, META, NVDA with real quotes 2019-02-08..2026-12-01 (the grid only used AMZN).
Everything else as the grid (1-week 70-delta puts + Rocket Guard, DRIP, next-day, bid + 25% of spread, puts x1.30).
Prices exclude dividends for both the strategy and buy & hold. Writes results/plain_block_holdouts.csv."""
import itertools, json, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

P = Path(__file__).resolve().parent.parent
R = P / "results"
WEEKS = [2, 3, 4, 5, 6, 7]
DELTAS = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40, "spec"]
TESTS = [("AMZN", "2016-12-02", "2019-02-07"), ("AAPL", "2019-02-08", "2026-12-01"), ("MSFT", "2019-02-08", "2026-12-01"),
         ("GOOGL", "2019-02-08", "2026-12-01"), ("META", "2019-02-08", "2026-12-01"), ("NVDA", "2019-02-08", "2026-12-01")]
G = {}


def init():
    from engine import load_market, load_chains, load_earnings
    ea = json.load(open(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\earnings.json"))
    for sym, _, _ in TESTS:
        G[sym] = (load_market(sym), load_chains(sym),
                  load_earnings() if sym == "AMZN" else sorted(pd.Timestamp(x) for x in ea[sym]))


def cg(s):
    s = s.dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1


def one(args):
    from engine import Cfg, run
    from metrics import stats
    (sym, a, b), w, d = args
    mk, ch, E = G[sym]
    dte = 7 * w
    cfg = Cfg(mode="real", lag=1, gap_delta=0.5, start=a, end=b, sym=sym, put_calib=True, call_dte=dte,
              call_dte_tol=3, use_r1_pause=False, use_blackout=False, fixed_delta=(None if d == "spec" else d),
              vx_tenor_table=True, vx_until=("2019-02-08" if sym == "AMZN" else None))
    eq, tr = run(cfg, mk=mk, chains=ch, earnings=E)
    rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
    s = stats(eq.equity, rf=rf, bench=ar)
    mix = (1 + (s["beta"] * ar + (1 - s["beta"]) * rf).loc[a:b].fillna(0)).cumprod()
    return dict(test=sym, weeks=w, delta=str(d), cagr=s["cagr"], bh=cg(mk.S.loc[a:b]), mix=cg(mix), maxdd=s["maxdd"],
                bh_dd=(mk.S.loc[a:b] / mk.S.loc[a:b].cummax() - 1).min(), beta=s["beta"], alpha_t=s["alpha_t"])


if __name__ == "__main__":
    t0 = time.time()
    jobs = list(itertools.product(TESTS, WEEKS, DELTAS))
    rows = []
    with ProcessPoolExecutor(3, initializer=init) as ex:
        for i, r in enumerate(ex.map(one, jobs, chunksize=3)):
            rows.append(r)
            if i % 30 == 0:
                print(f"{i+1}/{len(jobs)} [{time.time()-t0:.0f}s]", flush=True)
    d = pd.DataFrame(rows)
    d["vs_bh"] = d.cagr - d.bh; d["vs_mix"] = d.cagr - d.mix
    d.to_csv(R / "plain_block_holdouts.csv", index=False)
    print("done", len(d), round(time.time() - t0), "s")
