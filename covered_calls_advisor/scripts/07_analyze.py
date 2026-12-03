"""Analyse the backtest runs: strategy vs SPY total return, a same-beta SPY + T-bill mix, CBOE BXM and PUT, and the
random-pick placebo; sub-periods; cost stress; trade statistics. Writes results/bt_summary.csv and prints tables."""
import io
from pathlib import Path
import numpy as np, pandas as pd, requests
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
AMZN_D = Path(r"C:\Users\amitr\Documents\Claude\amzn_wheel_audit\data")
spy = pd.read_csv(AMZN_D / "SPY.csv", parse_dates=["date"]).set_index("date").adj_close
irx = pd.read_csv(AMZN_D / "_IRX_long.csv", parse_dates=["date"]).set_index("date").close / 100


def load(name):
    e = pd.read_csv(R / f"bt_{name}_equity.csv", parse_dates=["date"]).set_index("date")
    return e.equity


base = load("base")
idx = base.index
rf = (irx.reindex(idx).ffill().shift(1) * idx.to_series().diff().dt.days / 365).fillna(0)
spy_r = spy.reindex(idx).ffill().pct_change()
cboe = {}
for nm in ["BXM", "PUT"]:
    try:
        t = requests.get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{nm}_History.csv",
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
        df = pd.read_csv(io.StringIO(t))
    except Exception:
        df = pd.read_csv(Path(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux") / f"cboe_{nm}.csv")
    df.columns = [c.strip().upper() for c in df.columns]
    s = df.set_index(pd.to_datetime(df.DATE))[nm].astype(float)
    cboe[nm] = s.reindex(idx).ffill()


def row(name, eq, period=None):
    e = eq if period is None else eq.loc[period[0]:period[1]]
    s = stats(e.dropna(), rf=rf, bench=spy_r)
    return dict(name=name, period=period[2] if period else "full", cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"],
                beta=s.get("beta"), alpha=s.get("alpha_ann"), alpha_t=s.get("alpha_t"), worst_month=s["worst_month"],
                worst_year=s["worst_year"])


rows = []
runs = ["base", "V2_neutral_strike", "V3_trend_factor_strike", "V4_author_readings", "V5_rsi14_only", "V6_no_oversold",
        "V7_sharp_drop", "V8_one_month", "base_fill_at_bid"]
curves = {n: load(n) for n in runs if (R / f"bt_{n}_equity.csv").exists()}
curves["SPY total return"] = spy.reindex(idx).ffill()
b = stats(curves["base"], rf=rf, bench=spy_r)["beta"]
curves[f"SPY {b*100:.0f}% + T-bills"] = (1 + (b * spy_r + (1 - b) * rf).fillna(0)).cumprod()
for nm, s in cboe.items():
    curves[f"CBOE {nm}"] = s
pl = [load(f"placebo_{k:02d}") for k in range(20) if (R / f"bt_placebo_{k:02d}_equity.csv").exists()]
periods = [None, ("2019-02-01", "2021-12-31", "2019-21"), ("2022-01-01", "2022-12-31", "2022"),
           ("2023-01-01", "2026-12-31", "2023-26")]
for per in periods:
    for nm, eq in curves.items():
        rows.append(row(nm, eq, per))
    if pl:
        ps = [row("placebo", e, per) for e in pl]
        rows.append(dict(name=f"Random-pick placebo, median of {len(pl)}", period=per[2] if per else "full",
                         **{k: float(np.median([x[k] for x in ps])) for k in ["cagr", "maxdd", "sharpe", "beta", "alpha", "alpha_t",
                                                                               "worst_month", "worst_year"]}))
T = pd.DataFrame(rows); T.to_csv(R / "bt_summary.csv", index=False)
pd.set_option("display.width", 250)
for per in ["full", "2019-21", "2022", "2023-26"]:
    t = T[T.period == per].copy()
    for c in ["cagr", "maxdd", "alpha", "worst_month", "worst_year"]:
        t[c] = (t[c] * 100).round(1)
    for c in ["sharpe", "beta", "alpha_t"]:
        t[c] = t[c].astype(float).round(2)
    print(f"\n=== {per} ===")
    print(t.drop(columns="period").to_string(index=False))
if pl:
    pc = [row("p", e)["cagr"] for e in pl]
    print(f"\nplacebo CAGR: min {min(pc)*100:.1f}%, median {np.median(pc)*100:.1f}%, max {max(pc)*100:.1f}%; "
          f"base {row('b', curves['base'])['cagr']*100:.1f}% (rank {sum(c > row('b', curves['base'])['cagr'] for c in pc)+1} of {len(pc)+1})")

# trade statistics for the base run
calls = pd.read_csv(R / "bt_base_calls.csv", parse_dates=["t", "exp", "t_end"])
closed = pd.read_csv(R / "bt_base_closed.csv", parse_dates=["entry_t", "exit_t"])
closed["ret"] = (closed.exit_value + closed.credits + closed.divs) / closed.entry_cost - 1
closed["days"] = (closed.exit_t - closed.entry_t).dt.days
print(f"\nbase: {len(calls)} calls sold ({(calls.kind=='entry').sum()} with a new position, {(calls.kind=='resell').sum()} re-sold); "
      f"outcomes {calls.result.value_counts().to_dict()}")
print(f"positions closed {len(closed)}: how {closed.how.value_counts().to_dict()}; win rate {(closed.ret>0).mean():.1%}; "
      f"mean return {closed.ret.mean()*100:.2f}%, median {closed.ret.median()*100:.2f}%, worst {closed.ret.min()*100:.1f}%, "
      f"mean holding {closed.days.mean():.0f} days")
print("calls by meter band:", calls.band.value_counts().to_dict())
print("worst 5 positions:"); print(closed.nsmallest(5, "ret")[["sym", "entry_t", "exit_t", "how", "ret"]].to_string(index=False))
