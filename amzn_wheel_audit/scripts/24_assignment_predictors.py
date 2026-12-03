"""What predicts that a 2-week call ends in the money (is assigned), beyond what its delta already says?

Data: every chain day, the expiry nearest 14 days, the listed calls nearest 0.10, 0.20 and 0.30 delta.
Market probability of assignment = N(d2) from the contract's own real implied vol (the risk-neutral chance it ends
in the money). Outcome = close on expiry day above the strike.
Features are all known at the close of the sale day. Each is tested by logistic regression
    ITM ~ logit(market probability) + feature (standardized)
with standard errors clustered by expiry date (several sale days and strikes share one expiry).
Discovery: AMZN 2019-02..2022-12. Validation: AMZN 2023-01..2026-11, and AAPL, MSFT, GOOGL, META, NVDA 2019-26.
A predictor counts only if it is significant in discovery and has the same sign and is significant in validation.
Writes results/assignment_dataset.csv and results/assignment_predictors.csv."""
import json
from math import log, sqrt
import numpy as np, pandas as pd
import statsmodels.api as sm
from statistics import NormalDist
from engine import load_market, load_chains, load_earnings, regime_table

ND = NormalDist()
ea = json.load(open(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\earnings.json"))
qqq = pd.read_csv("../data/QQQ.csv", parse_dates=["date"]).set_index("date").close


def build(sym):
    mk = load_market(sym); CH = load_chains(sym)
    E = np.array(load_earnings() if sym == "AMZN" else sorted(pd.Timestamp(x) for x in ea[sym]), dtype="datetime64[ns]")
    S = mk.S; lr = np.log(S).diff()
    f = pd.DataFrame(index=mk.index)
    f["mom5"] = np.log(S / S.shift(5)); f["mom10"] = np.log(S / S.shift(10)); f["mom20"] = np.log(S / S.shift(20))
    f["mom60"] = np.log(S / S.shift(60))
    f["off_high20"] = S / S.rolling(20).max() - 1; f["off_high252"] = S / S.rolling(252).max() - 1
    f["vs_sma50"] = S / S.rolling(50).mean() - 1; f["vs_sma200"] = S / mk.sma200 - 1
    f["rv21"] = mk.rv21; f["rv5"] = lr.rolling(5).std() * sqrt(252)
    f["vix"] = mk.vix; f["vix_chg5"] = mk.vix - mk.vix.shift(5)
    d = S.diff(); up = d.clip(lower=0).ewm(alpha=1 / 14).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / 14).mean()
    f["rsi14"] = 100 - 100 / (1 + up / dn)
    f["qqq_mom20"] = np.log(qqq / qqq.shift(20)).reindex(mk.index)
    f["qqq_vs_sma200"] = (qqq / qqq.rolling(200).mean() - 1).reindex(mk.index)
    lab, _ = regime_table(mk); f["regime_R1"] = (lab == "R1").astype(float)
    f["up_days_10"] = (lr > 0).rolling(10).sum()
    rows = []
    for day in sorted(CH):
        if day not in f.index:
            continue
        g = CH[day]; c = g[g.cp == "C"]
        if c.empty:
            continue
        e = min(c.expiration.unique(), key=lambda x: abs((x - day).days - 14))
        q = c[c.expiration == e]
        end_i = mk.index.searchsorted(e, side="right") - 1
        if end_i < 0 or mk.index[end_i] <= day or e > mk.index[-1]:
            continue
        S_exp = S.iloc[end_i]; S0 = S[day]; T = (e - day).days / 365; r = mk.irx[day] if mk.irx[day] == mk.irx[day] else 0.0
        atm = q.loc[(q.delta - 0.5).abs().idxmin()]
        q10 = q.loc[(q.delta - 0.10).abs().idxmin()]
        spans = bool(np.any((E > np.datetime64(day)) & (E <= np.datetime64(e))))
        for tgt in (0.10, 0.20, 0.30):
            row = q.loc[(q.delta - tgt).abs().idxmin()]
            K, v = float(row.strike), float(row.iv)
            d2 = (log(S0 / K) + (r - 0.5 * v * v) * T) / (v * sqrt(T))
            p = ND.cdf(d2)
            rec = dict(sym=sym, date=day, expiry=e, target=tgt, delta=float(row.delta), p_mkt=p, K=K, S0=S0, S_exp=S_exp,
                       itm=int(S_exp > K), otm_pct=K / S0 - 1, iv=v, iv_atm=float(atm.iv), skew10=float(q10.iv) / float(atm.iv),
                       spans_earn=float(spans))
            rec.update(f.loc[day].to_dict())
            rec["iv_over_rv"] = float(atm.iv) / rec["rv21"] if rec["rv21"] else np.nan
            rows.append(rec)
    return pd.DataFrame(rows)


data = pd.concat([build(s) for s in ["AMZN", "AAPL", "MSFT", "GOOGL", "META", "NVDA"]], ignore_index=True)
data = data[(data.p_mkt > 0.01) & (data.p_mkt < 0.6)]
data.to_csv("../results/assignment_dataset.csv", index=False)

FEATS = ["mom5", "mom10", "mom20", "mom60", "off_high20", "off_high252", "vs_sma50", "vs_sma200", "rsi14", "up_days_10",
         "rv21", "rv5", "iv_atm", "iv_over_rv", "skew10", "vix", "vix_chg5", "qqq_mom20", "qqq_vs_sma200",
         "regime_R1", "spans_earn"]


def fit(df, feat, mu=None, sd=None):
    x = df[[feat]].copy()
    mu = x[feat].mean() if mu is None else mu; sd = x[feat].std() if sd is None else sd
    z = (x[feat] - mu) / sd
    lp = np.log(df.p_mkt / (1 - df.p_mkt))
    X = sm.add_constant(pd.DataFrame({"logit_p": lp, "z": z}))
    ok = X.notna().all(axis=1)
    m = sm.Logit(df.itm[ok], X[ok]).fit(disp=0, cov_type="cluster",
                                         cov_kwds={"groups": pd.factorize(df.sym[ok] + df.expiry[ok].astype(str))[0]})
    return m.params["z"], m.tvalues["z"], mu, sd


amzn = data[data.sym == "AMZN"]
disc = amzn[amzn.date < "2023-01-01"]; val = amzn[amzn.date >= "2023-01-01"]; oth = data[data.sym != "AMZN"]
print(f"observations: AMZN discovery {len(disc)} ({disc.expiry.nunique()} expiries), AMZN validation {len(val)} "
      f"({val.expiry.nunique()} expiries), other stocks {len(oth)}")
print("\nbase rates (all AMZN): realized in-the-money vs market probability, by target delta")
print(amzn.groupby("target").agg(n=("itm", "size"), realized=("itm", "mean"), market_prob=("p_mkt", "mean"),
                                 delta=("delta", "mean")).round(3).to_string())
for nm, df in [("AMZN 2019-22", disc), ("AMZN 2023-26", val), ("other 5 stocks", oth)]:
    print(f"{nm}: realized {df.itm.mean():.3f} vs market prob {df.p_mkt.mean():.3f}")

res = []
for ft in FEATS:
    b1, t1, mu, sd = fit(disc, ft)
    b2, t2, _, _ = fit(val, ft, mu, sd)
    b3, t3, _, _ = fit(oth, ft)
    res.append(dict(feature=ft, disc_coef=b1, disc_t=t1, val_coef=b2, val_t=t2, other_coef=b3, other_t=t3))
r = pd.DataFrame(res)
r["passes"] = (r.disc_t.abs() > 2) & (np.sign(r.val_t) == np.sign(r.disc_t)) & (r.val_t.abs() > 2)
r.to_csv("../results/assignment_predictors.csv", index=False)
print("\nlogit coefficient per 1 standard deviation of the feature, controlling for the market probability "
      "(t-stats clustered by expiry):")
print(r.round(2).sort_values("disc_t", key=abs, ascending=False).to_string(index=False))

# readable view for the strongest features: realized vs market probability by tercile (AMZN, all years)
print("\nAMZN all years: realized in-the-money rate minus market probability, by tercile of each feature (points)")
for ft in r.sort_values("disc_t", key=abs, ascending=False).feature.head(6):
    x = amzn.dropna(subset=[ft]).copy()
    x["bucket"] = pd.qcut(x[ft], 3, labels=["low", "mid", "high"], duplicates="drop")
    gb = x.groupby("bucket", observed=True).apply(lambda g: pd.Series({"n": len(g), "realized": g.itm.mean(),
                                                                       "market": g.p_mkt.mean()}))
    gb["excess_pts"] = (gb.realized - gb.market) * 100
    print(f"  {ft}: " + "  ".join(f"{b}: {v:+.1f} (n={int(n)})" for b, v, n in zip(gb.index, gb.excess_pts, gb.n)))
