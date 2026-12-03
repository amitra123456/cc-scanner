"""User's version across call tenor x delta: after a call-away, sell at-the-money 1-week cash-secured puts until
assigned (no Rocket Guard); every dollar not needed as collateral (call and put premiums, excess cash, leftover after
assignment) goes into shares immediately. Calibrated 1-week put prices (scripts/16).
Two call rule sets: plain (no earnings rule, no R1 pause) and spec (14-day blackout, R1 pause).
Tests: AMZN 10 years (VXAZN-priced before 2019-02-08, real quotes after) and AAPL, MSFT, GOOGL, META, NVDA
(real quotes 2019-02-08..2026-12-01; prices exclude dividends for strategy and buy & hold).
Writes results/user_version_grid.csv and results/user_version_curves_amzn.parquet."""
import itertools, json, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

P = Path(__file__).resolve().parent.parent
R = P / "results"
WEEKS = [2, 3, 4, 5, 6, 7]
DELTAS = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40, "spec"]
RULES = ["plain", "spec"]
TESTS = [("AMZN", "2016-12-02", "2026-12-01"), ("AAPL", "2019-02-08", "2026-12-01"), ("MSFT", "2019-02-08", "2026-12-01"),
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
    (sym, a, b), w, d, rules = args
    mk, ch, E = G[sym]
    dte = 7 * w
    cfg = Cfg(mode="real", lag=1, gap_delta=0.5, start=a, end=b, sym=sym, put_calib=True, call_dte=dte, call_dte_tol=3,
              use_r1_pause=(rules == "spec"), use_blackout=(rules == "spec"), blackout_days=14,
              fixed_delta=(None if d == "spec" else d), vx_tenor_table=True,
              vx_until=("2019-02-08" if sym == "AMZN" else None),
              put_delta=-0.50, rocket_guard=False, all_in=True)
    eq, tr = run(cfg, mk=mk, chains=ch, earnings=E)
    rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
    out = []
    spans = [(a, b, "full")] + ([("2016-12-02", "2019-02-07", "2016-19"), ("2019-02-08", "2026-12-01", "2019-26")]
                                if sym == "AMZN" else [])
    for a2, b2, lab in spans:
        e2 = eq.equity.loc[a2:b2]
        s = stats(e2, rf=rf, bench=ar)
        mix = (1 + (s["beta"] * ar + (1 - s["beta"]) * rf).loc[a2:b2].fillna(0)).cumprod()
        out.append(dict(test=sym, span=lab, rules=rules, weeks=w, delta=str(d), cagr=s["cagr"], bh=cg(mk.S.loc[a2:b2]),
                        mix=cg(mix), maxdd=s["maxdd"], bh_dd=(mk.S.loc[a2:b2] / mk.S.loc[a2:b2].cummax() - 1).min(),
                        beta=s["beta"], alpha=s["alpha_ann"], alpha_t=s["alpha_t"],
                        days_in_put_phase=float(eq.put_open.loc[a2:b2].mean())))
    curve = eq.equity if sym == "AMZN" else None
    return out, (f"{rules}|w{w}|d{d}", curve)


if __name__ == "__main__":
    t0 = time.time()
    jobs = list(itertools.product(TESTS, WEEKS, DELTAS, RULES))
    rows = []; curves = {}
    with ProcessPoolExecutor(3, initializer=init) as ex:
        for i, (out, (k, c)) in enumerate(ex.map(one, jobs, chunksize=3)):
            rows += out
            if c is not None:
                curves[k] = c
            if i % 50 == 0:
                print(f"{i+1}/{len(jobs)} [{time.time()-t0:.0f}s]", flush=True)
    d = pd.DataFrame(rows); d["vs_bh"] = d.cagr - d.bh; d["vs_mix"] = d.cagr - d.mix
    d.to_csv(R / "user_version_grid.csv", index=False)
    pd.DataFrame(curves).to_parquet(R / "user_version_curves_amzn.parquet")
    print("done", len(jobs), "runs", round(time.time() - t0), "s")
