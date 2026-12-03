"""10-year test with the best available real data, plus baselines, ablations, cost stress, start-day sweep,
placebo regimes and other stocks. Writes results/*.csv and prints tables.

Pricing for the 10-year headline:
  2016-12-02 .. 2019-02-07  'vx'  : Black-Scholes with Cboe VXAZN (real AMZN 30-day implied vol) x ratio calibrated
                                     on 2019-26 chains, plus the 2019-21 median real spread. No real quotes exist here.
  2019-02-08 .. 2026-12-01  'real': DoltHub end-of-day bid/ask quotes (1-week puts: hybrid, see engine.py).
"""
import json, pickle, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent
R = P / "results"; R.mkdir(exist_ok=True)
mk = load_market(); E = load_earnings(); CH = load_chains()
START, END, VXU = "2016-12-02", "2026-12-01", "2019-02-08"
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0)
amzn_r = mk.S.pct_change()
# put_calib=True: modelled 1-week put time value corrected from 248 real Alpaca trades, earnings-aware (scripts/16)
H = dict(mode="real", lag=1, gap_delta=0.5, start=START, end=END, vx_until=VXU, put_calib=True)
which = sys.argv[1:] or ["main", "subperiods", "ablate", "cost", "starts", "placebo", "others"]
t0 = time.time()


def srow(name, eq, bench=None, **kw):
    s = stats(eq, rf=rf, bench=amzn_r if bench is None else bench)
    return dict(name=name, cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"], beta=s.get("beta"),
                alpha=s.get("alpha_ann"), alpha_t=s.get("alpha_t"), worst_month=s["worst_month"],
                worst_year=s["worst_year"], uw_days=s["max_uw_days"], **kw)


def show(rows, fn):
    t = pd.DataFrame(rows); t.to_csv(R / fn, index=False)
    d = t.copy()
    for c in ["cagr", "maxdd", "alpha", "worst_month", "worst_year"]:
        if c in d:
            d[c] = (d[c] * 100).round(1)
    for c in ["sharpe", "beta", "alpha_t"]:
        if c in d:
            d[c] = d[c].astype(float).round(2)
    print(d.to_string(index=False), flush=True)
    return t


def go(name, **over):
    cfg = Cfg(**{**H, **over})
    eq, tr = run(cfg, mk=mk, chains=CH, earnings=E)
    return eq, tr


curves = {}
if "main" in which or "subperiods" in which:
    rows = []
    win = mk.loc[START:END]
    curves["Buy & hold AMZN"] = win.S / win.S.iloc[0]
    curves["T-bills"] = (1 + rf.loc[START:END]).cumprod()
    eq, tr = go("headline"); curves["Strategy (real data)"] = eq.equity / eq.equity.iloc[0]
    pickle.dump((eq, tr), open(R / "headline_10y.pkl", "wb"))
    eqm, trm = run(Cfg(mode="bs", lag=0, gap_delta=0.5, start=START, end=END), mk=mk, earnings=E)
    curves["Strategy (spec's model prices)"] = eqm.equity / eqm.equity.iloc[0]
    pickle.dump((eqm, trm), open(R / "specmodel_10y.pkl", "wb"))
    s = stats(eq.equity, rf=rf, bench=amzn_r); b = s["beta"]
    curves[f"AMZN {b*100:.0f}% + T-bills"] = (1 + (b * amzn_r + (1 - b) * rf).loc[START:END].fillna(0)).cumprod()
    # 200-day trend rule: hold AMZN when the previous close is above its 200-day average, else T-bills; 5bp/switch
    on = (mk.S > mk.sma200).shift(1).astype(float)
    tr_r = on * amzn_r + (1 - on) * rf - on.diff().abs().fillna(0) * 0.0005
    curves["Trend rule (AMZN above 200-day avg, else T-bills)"] = (1 + tr_r.loc[START:END].fillna(0)).cumprod()
    eqp, trp = go("plain", fixed_delta=0.30, use_r1_pause=False, use_blackout=False)
    curves["Plain wheel: 30-delta call every 2 weeks (real data)"] = eqp.equity / eqp.equity.iloc[0]
    bxm = pd.read_csv(Path(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\cboe_BXM.csv"))
    bxm.columns = [c.strip().upper() for c in bxm.columns]
    bxm["DATE"] = pd.to_datetime(bxm["DATE"]); bxm = bxm.set_index("DATE")["BXM"].astype(float)
    bxm = bxm.loc[START:END]
    if len(bxm) and bxm.index[-1] >= pd.Timestamp("2026-11-01"):
        curves["CBOE BXM (S&P 500 buy-write)"] = bxm / bxm.iloc[0]
    for k, v in curves.items():
        c = pickle.dumps(None)
    C = pd.DataFrame(curves).ffill()
    C.to_parquet(R / "curves_10y.parquet")
    for k in C:
        rows.append(srow(k, C[k].dropna()))
    print(f"\n=== 10 years {START} to {END} (pre-{VXU} priced from VXAZN, after from real quotes) ===")
    show(rows, "table_10y.csv")
    c = tr[tr.cp == "C"]; p = tr[tr.cp == "P"]
    print("calls", len(c), "called away", int((c.result == "called").sum()), "puts", len(p),
          "assigned", int((p.result == "assigned").sum()), "rocket guard", int((p.result == "expired").sum()),
          "final shares", round(eq.shares.iloc[-1], 1), "final equity x37017", round(eq.equity.iloc[-1] / eq.equity.iloc[0] * 37017))
    cm = trm[trm.cp == "C"]
    print("spec-model run: calls", len(cm), "called", int((cm.result == "called").sum()), "final x37017",
          round(eqm.equity.iloc[-1] / eqm.equity.iloc[0] * 37017))

    if "subperiods" in which:
        rows = []
        per = [("2016-12-02", "2019-02-07", "Dec 2016-Feb 2019 (VXAZN-priced)"),
               ("2019-02-08", "2021-12-31", "Feb 2019-2021 (real quotes)"),
               ("2022-01-01", "2022-12-31", "2022 bear market (real quotes)"),
               ("2023-01-01", "2026-12-01", "2023-2026 (real quotes)")]
        for a, b_, lab in per:
            for k in ["Strategy (real data)", "Strategy (spec's model prices)", "Buy & hold AMZN",
                      [c for c in C if c.startswith("AMZN ")][0], "Plain wheel: 30-delta call every 2 weeks (real data)"]:
                rows.append(srow(k, C[k].loc[a:b_].dropna(), period=lab))
        print("\n=== sub-periods ===")
        show(rows, "table_subperiods.csv")
        yr = C.resample("YE").last().pct_change()
        yr.iloc[0] = C.resample("YE").last().iloc[0] / C.iloc[0] - 1
        yr.index = yr.index.year
        print("\n=== calendar-year returns % ===")
        print((yr[["Strategy (real data)", "Strategy (spec's model prices)", "Buy & hold AMZN",
                   [c for c in C if c.startswith("AMZN ")][0]]] * 100).round(1).to_string())
        yr.to_csv(R / "calendar_years.csv")
        # concentration: share of total log growth from the 10 best days
        lr = np.log(C["Strategy (real data)"]).diff().dropna()
        print("best 10 days = %.0f%% of total log growth; worst day %.1f%%" %
              (lr.nlargest(10).sum() / lr.sum() * 100, (np.exp(lr.min()) - 1) * 100))
    print(f"[{time.time()-t0:.0f}s]", flush=True)

if "ablate" in which:
    rows = []
    for name, over in [("Strategy as specified", {}),
                       ("No R1 pause (R1 days sell 30-delta)", dict(use_r1_pause=False)),
                       ("No earnings blackout", dict(use_blackout=False)),
                       ("No Rocket Guard (keep selling puts until assigned)", dict(rocket_guard=False)),
                       ("No puts: buy shares back at the call-away close", dict(phase2="rebuy")),
                       ("Regime table replaced by fixed 25-delta (R1 pause + blackout kept)", dict(fixed_delta=0.25)),
                       ("Fixed 18-delta (R1 pause + blackout kept)", dict(fixed_delta=0.18)),
                       ("Gap days sell 30-delta instead of 50-delta", dict(gap_delta=0.30)),
                       ("Leftover cash after puts invested in shares", dict(invest_leftover=True)),
                       ("Same-close execution", dict(lag=0)),
                       ("Plain wheel: 30-delta every 2 weeks, no pause, no blackout",
                        dict(fixed_delta=0.30, use_r1_pause=False, use_blackout=False))]:
        eq, tr = go(name, **over)
        c = tr[tr.cp == "C"]
        rows.append(srow(name, eq.equity, n_calls=len(c), called=int((c.result == "called").sum())))
        print(f"  {name} done [{time.time()-t0:.0f}s]", flush=True)
    print("\n=== ablations (10 years, real data) ===")
    show(rows, "table_ablations.csv")

if "cost" in which:
    rows = []
    for name, f in [("Fill at mid (no spread cost)", 0.5), ("Base: bid + 25% of spread", 0.25),
                    ("2x cost: fill at bid", 0.0), ("3x cost: bid - 25% of spread", -0.25)]:
        eq, tr = go(name, fill_f=f)
        rows.append(srow(name, eq.equity))
    print("\n=== option cost stress (10 years) ===")
    show(rows, "table_costs.csv")

if "starts" in which:
    rows = []
    days = mk.loc[START:].index[:10]
    for d in days:
        for mode in ("real", "bs"):
            if mode == "real":
                eq, tr = go("s", start=str(d.date()))
            else:
                eq, tr = run(Cfg(mode="bs", lag=0, gap_delta=0.5, start=str(d.date()), end=END), mk=mk, earnings=E)
            s = stats(eq.equity, rf=rf, bench=amzn_r)
            rows.append(dict(start=d.date(), pricing=mode, cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"],
                             alpha_t=s["alpha_t"]))
    t = pd.DataFrame(rows); t.to_csv(R / "table_startdays.csv", index=False)
    print("\n=== 10 start days ===")
    print(t.groupby("pricing")[["cagr", "maxdd", "sharpe", "alpha_t"]].agg(["min", "median", "max"]).round(3).to_string())
    print(f"[{time.time()-t0:.0f}s]", flush=True)

if "placebo" in which:
    from engine import regime_table
    lab, dl = regime_table(mk, 0.5)
    valid = dl.dropna().index
    rng = np.random.default_rng(7)
    rows = []
    eq, tr = go("real")
    base = stats(eq.equity, rf=rf, bench=amzn_r)
    for k in rng.integers(252, len(valid) - 252, size=20):
        so = pd.DataFrame({"lab": np.roll(lab.loc[valid].values, k), "delta": np.roll(dl.loc[valid].values, k)},
                          index=valid)
        eqp, _ = go("placebo", signal_override=so)
        s = stats(eqp.equity, rf=rf, bench=amzn_r)
        rows.append(dict(shift_days=int(k), cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"]))
    t = pd.DataFrame(rows); t.to_csv(R / "table_placebo.csv", index=False)
    print("\n=== placebo: regime labels shifted in time by a random 1+ years (20 runs) ===")
    print("real regimes: CAGR %.1f%% DD %.1f%% Sharpe %.2f" % (base["cagr"] * 100, base["maxdd"] * 100, base["sharpe"]))
    print(t[["cagr", "maxdd", "sharpe"]].describe().round(3).to_string())
    print("share of placebos with higher CAGR:", (t.cagr >= base["cagr"]).mean(),
          " higher Sharpe:", (t.sharpe >= base["sharpe"]).mean())
    print(f"[{time.time()-t0:.0f}s]", flush=True)

if "others" in which:
    earn_all = json.load(open(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\earnings.json"))
    rows = []
    for sym in ["AAPL", "MSFT", "GOOGL", "META", "NVDA", "AMZN"]:
        mks = load_market(sym); chs = load_chains(sym)
        Es = sorted(pd.Timestamp(d) for d in earn_all[sym]) if sym != "AMZN" else E
        a = str(sorted(chs)[0].date())
        rfs = (mks.irx.shift(1) * mks.index.to_series().diff().dt.days / 365).fillna(0)
        rs = mks.S.pct_change()
        eq, tr = run(Cfg(mode="real", lag=1, gap_delta=0.5, start=a, end=END, sym=sym, put_calib=True),
                     mk=mks, chains=chs, earnings=Es)
        s = stats(eq.equity, rf=rfs, bench=rs)
        bh = stats(mks.S.loc[a:END], rf=rfs, bench=rs)
        mix = (1 + (s["beta"] * rs + (1 - s["beta"]) * rfs).loc[a:END].fillna(0)).cumprod()
        sm = stats(mix, rf=rfs, bench=rs)
        rows.append(dict(sym=sym, start=a, strat_cagr=s["cagr"], bh_cagr=bh["cagr"], mix_cagr=sm["cagr"],
                         strat_dd=s["maxdd"], bh_dd=bh["maxdd"], mix_dd=sm["maxdd"], strat_sharpe=s["sharpe"],
                         bh_sharpe=bh["sharpe"], beta=s["beta"], alpha=s["alpha_ann"], alpha_t=s["alpha_t"]))
        print(f"  {sym} done [{time.time()-t0:.0f}s]", flush=True)
    t = pd.DataFrame(rows); t.to_csv(R / "table_other_stocks.csv", index=False)
    print("\n=== same rules on other mega-caps, real quotes 2019-02 to 2026-12 (price returns, dividends excluded) ===")
    d = t.copy()
    for c in [c for c in d if c.endswith(("cagr", "dd")) or c == "alpha"]:
        d[c] = (d[c] * 100).round(1)
    print(d.round(2).to_string(index=False))
print("total", round(time.time() - t0), "s")
