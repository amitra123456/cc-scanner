"""Live scan with the backtest rules, as of the latest close with option quotes.
Base (blog) rules: S&P 500 member; oversold RSI(14) < 30 or RSI(2) < 30; at-the-money IV above VIX; no earnings
before expiry; call spread <= 10% of mid; ranked by ATM IV / VIX; top 10. Strike from the current market-meter band
(nearest listed strike to price x (1 + m), ties to the lower strike); expiry the nearest listed 10-35 days out.
Also the 1-month variant (I4: expiry nearest 28 days within 21-35). Uses the latest close for signals, since the
trade would be placed in the next session. Writes results/scan_<date>.csv."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from cc_engine import Data, Cfg, BAND_M, pick_call, canon

P = Path(__file__).resolve().parent.parent; R = P / "results"
data = Data(start="2026-06-01", end="2026-12-31")
t = max(d for d in data.days if data.chain(d) is not None)
ch = data.chain(t)
members = data.members(t)
band = pd.read_csv(R / "meter_monthly.csv", parse_dates=[0], index_col=0).band.loc[:t].iloc[-1]
m = BAND_M[band]
vix = float(data.vix.loc[t]) / 100
print(f"scan date (latest close with quotes): {t.date()}   meter band: {band} (target strike {m*100:+.1f}% from price)   "
      f"VIX {vix*100:.2f}")

csym = ch.sym.map({u: canon(str(u)) for u in ch.sym.unique()})
groups = {k: g for k, g in ch.groupby(csym.values, sort=False)}
rows = []
for s in sorted(set(groups) & members):
    if s not in data.px:
        continue
    px = data.px[s]
    if t not in px.index:
        continue
    S = float(px.close.loc[t]); r14 = float(px.rsi14.loc[t]); r2 = float(px.rsi2.loc[t])
    f_ = float(px.split_factor_after.loc[t])
    if not (S == S and f_ == f_ and S > 0):
        continue
    g = groups[s].assign(strike=lambda x: x.strike / f_, bid=lambda x: x.bid / f_, ask=lambda x: x.ask / f_)
    for mode in ["nearest", "month"]:
        pc = pick_call(g, S, t, m, Cfg(dte_mode=mode, max_spread=1.0))
        if pc is None:
            continue
        E = data.earn.get(s)
        nxt = None
        if E is not None:
            fut = E[E > np.datetime64(t)]
            nxt = pd.Timestamp(fut[0]).date() if len(fut) else None
        earn_ok = E is not None and not np.any((E > np.datetime64(t)) & (E <= np.datetime64(pc["exp"])))
        fill = pc["bid"] + 0.25 * (pc["ask"] - pc["bid"])
        days = (pc["exp"] - t).days
        net = S - fill
        tv = fill - max(S - pc["K"], 0)
        ret_assigned = (pc["K"] - net) / net
        rows.append(dict(mode=mode, ticker=s, price=round(S, 2), rsi14=round(r14, 1), rsi2=round(r2, 1),
                         oversold=(r14 < 30) or (r2 < 30), atm_iv=round(pc["atm_iv"], 3),
                         iv_over_vix=round(pc["atm_iv"] / vix, 2), iv_ok=pc["atm_iv"] > vix, next_earnings=nxt,
                         earnings_ok=earn_ok, expiry=pd.Timestamp(pc["exp"]).date(), days=days, strike=round(pc["K"], 2),
                         pct_itm=round((S / pc["K"] - 1) * 100, 1), bid=round(pc["bid"], 2), ask=round(pc["ask"], 2),
                         est_fill=round(fill, 2), spread_pct=round((pc["ask"] - pc["bid"]) / (0.5 * (pc["ask"] + pc["bid"])) * 100, 1), time_value_pct=round(tv / S * 100, 2),
                         downside_protection_pct=round(fill / S * 100, 1), ret_if_assigned_pct=round(ret_assigned * 100, 2),
                         annualized_simple_pct=round(ret_assigned * 365 / days * 100, 1)))
X = pd.DataFrame(rows)
X.to_csv(R / f"scan_{t.date()}.csv", index=False)
cols = ["ticker", "price", "rsi14", "rsi2", "atm_iv", "iv_over_vix", "next_earnings", "expiry", "days", "strike", "pct_itm",
        "bid", "ask", "spread_pct", "est_fill", "time_value_pct", "downside_protection_pct", "ret_if_assigned_pct", "annualized_simple_pct"]
pd.set_option("display.width", 260)
for mode, lab in [("nearest", "BASE RULES (blog): ~2-week calls"), ("month", "VARIANT I4: ~1-month calls")]:
    q = X[(X["mode"] == mode) & X.oversold & X.iv_ok & X.earnings_ok].sort_values("iv_over_vix", ascending=False)
    print(f"\n=== {lab}: {len(q)} stocks pass all checks; top 10 by IV/VIX ===")
    print(q[cols].head(15).to_string(index=False))
q = X[X["mode"] == "nearest"]
print(f"\nfunnel (base): members with quotes {len(q)}, oversold {int(q.oversold.sum())}, + IV>VIX {int((q.oversold & q.iv_ok).sum())}, "
      f"+ no earnings before expiry {int((q.oversold & q.iv_ok & q.earnings_ok).sum())}")
