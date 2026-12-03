"""Is there a volatility premium to harvest? For each chain day, the ~2-week at-the-money implied vol (real quote)
against the volatility the stock actually realized from that close to the expiry close. Split by whether the option
spans an earnings date. Real quotes 2019-02..2026-11. Writes results/vol_premium.csv."""
import json
import numpy as np, pandas as pd
from engine import load_market, load_chains, load_earnings

ea = json.load(open(r"C:\Users\amitr\Documents\Claude\csp_nirvana_audit\data\aux\earnings.json"))
rows = []
for sym in ["AMZN", "AAPL", "MSFT", "GOOGL", "META", "NVDA"]:
    mk = load_market(sym); CH = load_chains(sym)
    E = np.array(load_earnings() if sym == "AMZN" else sorted(pd.Timestamp(x) for x in ea[sym]), dtype="datetime64[ns]")
    lr = np.log(mk.S).diff()
    for d in sorted(CH):
        g = CH[d]; c = g[g.cp == "C"]
        e = min(c.expiration.unique(), key=lambda x: abs((x - d).days - 14))
        q = c[c.expiration == e]
        j = (q.delta - 0.5).abs().idxmin()
        end = mk.index[mk.index.searchsorted(e, side="right") - 1]
        if end <= d or end > mk.index[-1]:
            continue
        r = lr.loc[d:end].iloc[1:]
        if len(r) < 5:
            continue
        rv = np.sqrt((r ** 2).mean() * 252)
        sp = bool(np.any((E > np.datetime64(d)) & (E <= np.datetime64(e))))
        rows.append(dict(sym=sym, d=d, iv=q.iv[j], rv=rv, spans_earn=sp, ret=float(np.exp(r.sum()) - 1)))
x = pd.DataFrame(rows); x.to_csv("../results/vol_premium.csv", index=False)
x["iv2"] = x.iv ** 2; x["rv2"] = x.rv ** 2
out = x.groupby(["sym", "spans_earn"]).agg(n=("iv", "size"), iv_med=("iv", "median"), rv_med=("rv", "median"),
                                           var_ratio=("iv2", "sum")).reset_index()
out["var_ratio"] = x.groupby(["sym", "spans_earn"]).iv2.sum().values / x.groupby(["sym", "spans_earn"]).rv2.sum().values
out["share_iv_above_rv"] = x.assign(a=x.iv > x.rv).groupby(["sym", "spans_earn"]).a.mean().values
print(out.round(3).to_string(index=False))
allv = x.groupby("spans_earn").apply(lambda g: pd.Series(dict(n=len(g), iv_med=g.iv.median(), rv_med=g.rv.median(),
                                                              var_ratio=(g.iv2.sum() / g.rv2.sum()),
                                                              share_iv_above_rv=(g.iv > g.rv).mean())))
print("\nall six stocks:\n", allv.round(3).to_string())
