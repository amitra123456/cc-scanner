"""Cash phase variants after a call-away (10 years, spec calls: 2-week regime table, blackout, R1 pause).
User's idea: sell at-the-money cash-secured puts; if not assigned, sell another; every dollar not needed as collateral
(premiums, excess cash, leftover after assignment) goes into shares immediately."""
import pickle
from pathlib import Path
import pandas as pd
from engine import Cfg, run, load_market, load_chains, load_earnings
from metrics import stats

P = Path(__file__).resolve().parent.parent; R = P / "results"
mk = load_market(); E = load_earnings(); CH = load_chains()
rf = (mk.irx.shift(1) * mk.index.to_series().diff().dt.days / 365).fillna(0); ar = mk.S.pct_change()
H = dict(mode="real", lag=1, gap_delta=0.5, start="2016-12-02", end="2026-12-01", vx_until="2019-02-08", put_calib=True)
V = [("Spec: 1-week 70-delta put + Rocket Guard (headline)", {}),
     ("Buy straight back at the call-away close", dict(phase2="rebuy")),
     ("1-week 70-delta put loop, no Rocket Guard (fixed)", dict(rocket_guard=False)),
     ("ATM 1-week put loop, all cash to shares (no put correction)", dict(put_delta=-0.50, rocket_guard=False, all_in=True, put_calib=False)),
     ("ATM 1-week put loop, all cash to shares (calibrated puts)", dict(put_delta=-0.50, rocket_guard=False, all_in=True)),
     ("ATM 2-week put loop, all cash to shares (real quotes)", dict(put_delta=-0.50, rocket_guard=False, all_in=True, put_tenor="chain", put_dte=14)),
     ("ATM 1-week put + Rocket Guard, all cash to shares", dict(put_delta=-0.50, all_in=True))]
rows = []; out = {}
for name, over in V:
    eq, tr = run(Cfg(**{**H, **over}), mk=mk, chains=CH, earnings=E)
    s = stats(eq.equity, rf=rf, bench=ar)
    p = tr[tr.cp == "P"]
    cash_days = (eq.put_open == 1).mean()
    rows.append(dict(name=name, cagr=s["cagr"], maxdd=s["maxdd"], sharpe=s["sharpe"], beta=s["beta"], alpha=s["alpha_ann"],
                     alpha_t=s["alpha_t"], puts=len(p), assigned=int((p.result == "assigned").sum()) if len(p) else 0,
                     share_of_days_in_put_phase=cash_days, final=eq.equity.iloc[-1] / eq.equity.iloc[0] * 37017))
    out[name] = (eq, tr)
rows.append(dict(name="Buy & hold AMZN", cagr=stats(mk.S.loc[H["start"]:H["end"]])["cagr"],
                 maxdd=stats(mk.S.loc[H["start"]:H["end"]])["maxdd"], final=mk.S.loc[H["end"]] / mk.S.loc[H["start"]] * 37017))
d = pd.DataFrame(rows); d.to_csv(R / "atm_put_loop.csv", index=False)
pickle.dump(out, open(R / "atm_put_loop.pkl", "wb"))
t = d.copy()
for c in ["cagr", "maxdd", "alpha", "share_of_days_in_put_phase"]:
    t[c] = (t[c] * 100).round(1)
for c in ["sharpe", "beta", "alpha_t"]:
    t[c] = t[c].astype(float).round(2)
t["final"] = t.final.round(0)
print(t.to_string(index=False))
